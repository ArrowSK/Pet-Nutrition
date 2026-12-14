"""Guarded supplemental feeding controller; adapter and durable store are injected.

Native feeding is independent and never switched off by this module.
A cloud acknowledgment is not physical confirmation.
"""
import asyncio
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo
from .ledger import valid_mass, utc_stamp

UNRESOLVED = frozenset({"reserved", "acknowledged", "unknown"})


@dataclass(frozen=True)
class FeedingPlan:
    plan_id: str
    timezone: str
    native_schedule_fingerprint: str
    baseline_portions: int
    daily_ceiling_portions: int
    max_extra_per_command: int
    portion_upper_g: float
    approved_daily_dry_g: float
    refill_below_g: float
    bowl_ceiling_g: float
    max_evidence_age_seconds: int

    def __post_init__(self):
        if not self.plan_id or not self.native_schedule_fingerprint:
            raise ValueError("Approved plan and verified native schedule required")
        ZoneInfo(self.timezone)
        for value in (self.baseline_portions, self.daily_ceiling_portions,
                      self.max_extra_per_command, self.max_evidence_age_seconds):
            if type(value) is not int or value <= 0:
                raise ValueError("Positive integer parameters required")
        if not self.baseline_portions <= self.daily_ceiling_portions or self.max_extra_per_command > 5:
            raise ValueError("Invalid portion bounds")
        for value in (self.portion_upper_g, self.approved_daily_dry_g,
                      self.refill_below_g, self.bowl_ceiling_g):
            if not valid_mass(value) or value <= 0:
                raise ValueError("Positive measured or approved mass required")
        if self.refill_below_g >= self.bowl_ceiling_g:
            raise ValueError("Refill threshold must be below bowl ceiling")
        if self.daily_ceiling_portions * self.portion_upper_g > self.approved_daily_dry_g:
            raise ValueError("Portion ceiling exceeds approved dry-food mass")


@dataclass(frozen=True)
class FeedingEvidence:
    timestamp: str
    day: str
    native_schedule_fingerprint: str
    native_enabled: bool
    offline_fallback_verified: bool
    baseline_adequacy_approved: bool
    supervision_completed: bool
    accounting_complete: bool
    feeder_healthy: bool
    bowl_g: float
    external_extra_portions_upper: int
    external_extra_grams_upper: float


def decision(plan, evidence, records, now, *, armed):
    """Return additional portions, or zero and a reason. No food restriction."""
    current = datetime.fromisoformat(utc_stamp(now))
    day = current.astimezone(ZoneInfo(plan.timezone)).date().isoformat()
    def blocked(reason):
        return {"portions": 0, "reason": reason, "day": day}
    if armed is not True:
        return blocked("not_armed")
    if any(row["status"] in UNRESOLVED for row in records.values()):
        return blocked("unresolved_command")
    if not all(flag is True for flag in (
            evidence.native_enabled, evidence.offline_fallback_verified,
            evidence.baseline_adequacy_approved, evidence.supervision_completed,
            evidence.accounting_complete, evidence.feeder_healthy)):
        return blocked("prerequisites_missing")
    if evidence.native_schedule_fingerprint != plan.native_schedule_fingerprint:
        return blocked("native_schedule_changed")
    age = (current - datetime.fromisoformat(utc_stamp(evidence.timestamp))).total_seconds()
    if evidence.day != day or not 0 <= age <= plan.max_evidence_age_seconds:
        return blocked("stale_evidence")
    if (not valid_mass(evidence.bowl_g)
            or type(evidence.external_extra_portions_upper) is not int
            or evidence.external_extra_portions_upper < 0
            or not valid_mass(evidence.external_extra_grams_upper)):
        return blocked("accounting_unknown")
    if evidence.bowl_g >= plan.refill_below_g:
        return blocked("bowl_above_threshold")
    # Reserve the entire native daily schedule, including future meals. All
    # attempted HA commands count, even if subsequently reconciled as failed.
    attempted = sum(row["portions"] for row in records.values() if row["day"] == day)
    reserved_grams = sum(row["portions"] * row["portion_upper_g"]
                         for row in records.values() if row["day"] == day)
    portions_left = plan.daily_ceiling_portions - plan.baseline_portions - attempted - evidence.external_extra_portions_upper
    grams_left = plan.approved_daily_dry_g - plan.baseline_portions * plan.portion_upper_g - reserved_grams - evidence.external_extra_grams_upper
    bowl_left = plan.bowl_ceiling_g - evidence.bowl_g
    portions = max(0, min(plan.max_extra_per_command, portions_left,
                           int(max(0, grams_left) // plan.portion_upper_g),
                           int(max(0, bowl_left) // plan.portion_upper_g)))
    return {"portions": portions, "reason": "eligible" if portions else "allowance_or_capacity_exhausted", "day": day}


class FeedingController:
    """One serialized writer; persist reservation before the single adapter call.

    A real adapter must provide an atomic explicit-portion command and verified
    fresh accounting. Do not construct this controller with a live adapter
    until hardware, storage and lifecycle gates have passed.
    """
    def __init__(self, *, save, dispense, snapshot=None):
        self.save = save
        self.dispense = dispense
        self.lock = asyncio.Lock()
        self.failed = False
        data = snapshot if snapshot is not None else {"schema": 1, "records": {}}
        if data.get("schema") != 1 or not isinstance(data.get("records"), dict):
            raise ValueError("Unknown command journal")
        self.records = {key: dict(row) for key, row in data["records"].items()}
        for key, row in self.records.items():
            if (not isinstance(key, str) or not key or
                    row.get("status") not in UNRESOLVED | {"confirmed", "not_dispensed"} or
                    type(row.get("portions")) is not int or not 1 <= row["portions"] <= 5 or
                    not valid_mass(row.get("portion_upper_g")) or row["portion_upper_g"] <= 0):
                raise ValueError("Invalid command journal")
            utc_stamp(row["timestamp"])

    def snapshot(self):
        return {"schema": 1, "records": {k: dict(v) for k, v in self.records.items()}}

    async def _persist(self, candidate):
        try:
            await self.save({"schema": 1, "records": {k: dict(v) for k, v in candidate.items()}})
        except BaseException:
            self.failed = True
            raise
        self.records = candidate

    async def attempt(self, *, request_id, plan, evidence, now, armed=False):
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("Stable request ID required")
        async with self.lock:
            if self.failed:
                raise RuntimeError("Command journal unavailable; control suspended")
            if request_id in self.records:
                return dict(self.records[request_id])
            result = decision(plan, evidence, self.records, now, armed=armed)
            if not result["portions"]:
                return result
            record = {"plan_id": plan.plan_id, "day": result["day"],
                      "timestamp": utc_stamp(now), "portions": result["portions"],
                      "portion_upper_g": plan.portion_upper_g, "status": "reserved"}
            await self._persist({**self.records, request_id: record})
            try:
                accepted = await self.dispense(record["portions"])
            except asyncio.CancelledError:
                # The durable reservation survives cancellation/restart.
                raise
            except Exception:
                accepted = False
            outcome = {**record, "status": "acknowledged" if accepted is True else "unknown"}
            await self._persist({**self.records, request_id: outcome})
            return dict(outcome)

    async def reconcile(self, request_id, *, physically_confirmed, evidence_note, timestamp):
        """Explicit independent confirmation; never automatically retry."""
        if type(physically_confirmed) is not bool or not isinstance(evidence_note, str) or not evidence_note.strip():
            raise ValueError("Independent reconciliation evidence required")
        async with self.lock:
            if self.failed:
                raise RuntimeError("Command journal unavailable")
            row = self.records[request_id]
            if row["status"] not in UNRESOLVED:
                raise ValueError("Already reconciled")
            stamp = utc_stamp(timestamp)
            if datetime.fromisoformat(stamp) < datetime.fromisoformat(row["timestamp"]):
                raise ValueError("Reconciliation predates attempt")
            updated = {**row, "status": "confirmed" if physically_confirmed else "not_dispensed",
                       "reconciled_at": stamp, "evidence_note": evidence_note}
            await self._persist({**self.records, request_id: updated})
            return dict(updated)
