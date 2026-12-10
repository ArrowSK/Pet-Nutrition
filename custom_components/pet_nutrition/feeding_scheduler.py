"""Development-only orchestration with injected clock, evidence and durable storage.

No HA timers or live device bindings are registered. Native feeding remains
independent. Each instance must own one feeder exclusively.
"""
import asyncio
from dataclasses import asdict, replace
from datetime import datetime
from zoneinfo import ZoneInfo
from .fallback import FallbackApproval, verify_fallback, canonical_schedule
from .feeding import FeedingPlan, FeedingEvidence, FeedingController, UNRESOLVED
from .ledger import utc_stamp


class FeedingScheduler:
    """Evaluate current evidence, never replay elapsed feeding opportunities.

    Storage callback must commit one complete snapshot atomically. Restart
    always disarms; the approved plan, approval and command journal survive.
    """
    def __init__(self, *, device_id, save, dispense, read_evidence, clock,
                 evaluation_interval_seconds, native_guard_seconds, snapshot=None):
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("Explicit feeder identity required")
        for value in (evaluation_interval_seconds, native_guard_seconds):
            if type(value) is not int or value <= 0:
                raise ValueError("Explicit positive timing parameters required")
        self.device_id = device_id
        self.save = save
        self.read_evidence = read_evidence
        self.clock = clock
        self.interval = evaluation_interval_seconds
        self.guard = native_guard_seconds
        self.lock = asyncio.Lock()
        self.armed = False
        self.failed = False
        self.last_status = {"reason": "restart_disarmed"}
        self.plan = None
        self.approval = None
        self.last_bucket = None
        data = snapshot if snapshot is not None else {
            "schema": 1, "device_id": device_id, "plan": None, "approval": None,
            "last_bucket": None, "journal": None}
        if data.get("schema") != 1 or data.get("device_id") != device_id:
            raise ValueError("Unknown or mismatched scheduler snapshot")
        if (data.get("plan") is None) != (data.get("approval") is None):
            raise ValueError("Incomplete persisted approval")
        if data.get("plan") is not None:
            self.plan = FeedingPlan(**data["plan"])
            self.approval = FallbackApproval(**data["approval"])
            self._validate_pair(self.plan, self.approval)
        self.last_bucket = data.get("last_bucket")
        if self.last_bucket is not None and type(self.last_bucket) is not int:
            raise ValueError("Invalid evaluation watermark")
        self.controller = FeedingController(save=self._save_journal,
            dispense=dispense, snapshot=data.get("journal"))

    def _validate_pair(self, plan, approval):
        if (not isinstance(plan, FeedingPlan) or not isinstance(approval, FallbackApproval)
                or approval.device_id != self.device_id
                or approval.fingerprint != plan.native_schedule_fingerprint
                or approval.baseline_portions != plan.baseline_portions
                or approval.timezone != plan.timezone):
            raise ValueError("Plan and independent fallback approval must match")

    def snapshot(self):
        return {"schema": 1, "device_id": self.device_id,
                "plan": asdict(self.plan) if self.plan else None,
                "approval": asdict(self.approval) if self.approval else None,
                "last_bucket": self.last_bucket, "journal": self.controller.snapshot()}

    async def _commit(self, data):
        try:
            await self.save(data)
        except BaseException:
            self.failed = True
            self.armed = False
            raise

    async def _save_journal(self, journal):
        await self._commit({**self.snapshot(), "journal": journal})

    async def configure(self, plan, approval):
        """Explicit configuration only; never arms or edits native schedules."""
        async with self.lock:
            self.armed = False
            if self.failed or self.controller.failed:
                raise RuntimeError("Storage unavailable")
            self._validate_pair(plan, approval)
            if any(row["status"] in UNRESOLVED for row in self.controller.records.values()):
                raise ValueError("Reconcile pending command before changing plan")
            # A different timezone could allocate the same food to different days.
            if self.plan and self.plan.timezone != plan.timezone and self.controller.records:
                raise ValueError("Timezone change requires independent journal migration")
            await self._commit({**self.snapshot(), "plan": asdict(plan),
                                "approval": asdict(approval)})
            self.plan, self.approval = plan, approval

    def _now(self):
        return datetime.fromisoformat(utc_stamp(self.clock()))

    async def _read(self):
        # The provider must obtain a fresh read-only snapshot and fresh independently
        # reconciled accounting; it cannot infer coverage from bowl weight.
        snapshot, evidence = await self.read_evidence()
        now = self._now()
        check = verify_fallback(snapshot, self.approval, self.plan, now.isoformat())
        if not check["verified"]:
            return now, None, check["reason"]
        if not isinstance(evidence, FeedingEvidence):
            return now, None, "accounting_unknown"
        canonical, _, _ = canonical_schedule(snapshot)
        local = now.astimezone(ZoneInfo(self.plan.timezone))
        seconds = local.hour * 3600 + local.minute * 60 + local.second
        for slot in canonical["slots"]:
            if not slot["enabled"]:
                continue
            hour, minute = map(int, slot["time"].split(":"))
            distance = abs(seconds - (hour * 3600 + minute * 60))
            if min(distance, 86400 - distance) <= self.guard:
                return now, None, "native_meal_guard"
        # Do not let caller-supplied booleans bypass the independent verifier.
        evidence = replace(evidence, native_enabled=True,
                           offline_fallback_verified=True,
                           baseline_adequacy_approved=True,
                           native_schedule_fingerprint=check["fingerprint"])
        return now, evidence, "verified"

    async def arm(self):
        """Explicit in-session arming; fresh verification without dispensing."""
        async with self.lock:
            self.armed = False
            if self.failed or self.controller.failed or self.plan is None:
                return False
            if any(r["status"] in UNRESOLVED for r in self.controller.records.values()):
                return False
            try:
                now, evidence, reason = await self._read()
                if evidence is None:
                    self.last_status = {"reason": reason}
                    return False
                from .feeding import decision
                result = decision(self.plan, evidence, self.controller.records,
                                  now.isoformat(), armed=True)
                if result["reason"] not in ("eligible", "bowl_above_threshold",
                                            "allowance_or_capacity_exhausted"):
                    self.last_status = result
                    return False
            except Exception:
                self.last_status = {"reason": "evidence_unavailable"}
                return False
            self.armed = True
            self.last_status = {"reason": "armed"}
            return True

    async def disarm(self):
        async with self.lock:
            self.armed = False
            self.last_status = {"reason": "disarmed"}

    async def tick(self):
        """One current opportunity only; no catch-up on restart or clock jump."""
        async with self.lock:
            if not self.armed or self.failed or self.controller.failed:
                self.last_status = {"reason": "not_armed_or_storage_unavailable"}
                return self.last_status
            if any(r["status"] in UNRESOLVED for r in self.controller.records.values()):
                self.armed = False
                self.last_status = {"reason": "unresolved_command"}
                return self.last_status
            try:
                now, evidence, reason = await self._read()
            except Exception:
                now, evidence, reason = None, None, "evidence_unavailable"
            if evidence is None:
                if reason != "native_meal_guard":
                    self.armed = False
                self.last_status = {"reason": reason}
                return self.last_status
            bucket = int(now.timestamp()) // self.interval
            if self.last_bucket is not None and bucket <= self.last_bucket:
                self.last_status = {"reason": "evaluation_already_processed"}
                return self.last_status
            # Reserve the opportunity even if no food is dispensed. A crash
            # before dispatch skips this opportunity, never replays it.
            await self._commit({**self.snapshot(), "last_bucket": bucket})
            self.last_bucket = bucket
            request_id = f"{self.device_id}:{self.interval}:{bucket}"
            try:
                result = await self.controller.attempt(request_id=request_id,
                    plan=self.plan, evidence=evidence, now=now.isoformat(), armed=True)
            except BaseException:
                self.armed = False
                raise
            if result.get("status") in UNRESOLVED or result.get("reason") not in (
                    "eligible", "bowl_above_threshold", "allowance_or_capacity_exhausted"):
                self.armed = False
            self.last_status = result
            return dict(result)

    async def reconcile(self, request_id, *, physically_confirmed, evidence_note, timestamp):
        """Independent owner reconciliation; never re-arms or releases budget."""
        async with self.lock:
            self.armed = False
            if datetime.fromisoformat(utc_stamp(timestamp)) > self._now():
                raise ValueError("Future reconciliation")
            return await self.controller.reconcile(request_id,
                physically_confirmed=physically_confirmed, evidence_note=evidence_note,
                timestamp=timestamp)
