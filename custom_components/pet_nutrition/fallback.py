"""Read-only native schedule verification. Never changes the feeder."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo
from .ledger import utc_stamp

DAILY = frozenset("1234567")


def canonical_schedule(snapshot):
    """Only accept the explicitly understood daily native schedule contract.

    Disabled rows are retained in the fingerprint. Unknown recurrence, duplicate
    times, missing fields and ambiguous types block control rather than guessing.
    """
    if not isinstance(snapshot, dict):
        raise ValueError("Schedule unavailable")
    if snapshot.get("mode") != "Scheduled" or snapshot.get("enabled") is not True:
        raise ValueError("Native Scheduled mode and global enable required")
    tz = snapshot.get("timezone")
    if not isinstance(tz, str) or not tz:
        raise ValueError("Device timezone unknown")
    ZoneInfo(tz)
    limit = snapshot.get("scheduled_limit")
    # Some feeders expose no native limit. Preserve unknown explicitly;
    # this does not verify bowl-full protection or authorize dispensing.
    if limit is not None and (type(limit) is not int or limit <= 0):
        raise ValueError("Invalid native bowl limit")
    rows = snapshot.get("slots")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Native schedule missing")
    slots = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid native slot")
        time, portions, repeat, enabled = (row.get(k) for k in
            ("time", "portions", "repeat", "enabled"))
        if not isinstance(time, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", time):
            raise ValueError("Invalid slot time")
        if time in seen:
            raise ValueError("Duplicate native meal time")
        seen.add(time)
        if type(portions) is not int or not 1 <= portions <= 5 or type(enabled) is not bool:
            raise ValueError("Unknown native slot quantity or enable")
        if not isinstance(repeat, str) or len(repeat.split(",")) != 7 or set(repeat.split(",")) != DAILY:
            raise ValueError("Only verified daily recurrence is supported")
        slots.append({"time": time, "portions": portions, "enabled": enabled})
    slots.sort(key=lambda slot: slot["time"])
    baseline = sum(slot["portions"] for slot in slots if slot["enabled"])
    if baseline <= 0:
        raise ValueError("No enabled native meals")
    canonical = {"mode": "Scheduled", "enabled": True, "timezone": tz,
                 "scheduled_limit": limit, "slots": slots}
    fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    return canonical, baseline, fingerprint


@dataclass(frozen=True)
class FallbackApproval:
    """Explicit owner approval, bound to one device and exact schedule."""
    device_id: str
    fingerprint: str
    baseline_portions: int
    timezone: str
    approved_at: str
    offline_test_at: str
    offline_test_reference: str
    adequate: bool

    def __post_init__(self):
        if not isinstance(self.device_id, str) or not self.device_id.strip():
            raise ValueError("Explicit device required")
        if not isinstance(self.fingerprint, str) or not re.fullmatch("[0-9a-f]{64}", self.fingerprint):
            raise ValueError("Exact verified schedule fingerprint required")
        if type(self.baseline_portions) is not int or self.baseline_portions <= 0:
            raise ValueError("Explicit positive baseline required")
        ZoneInfo(self.timezone)
        if self.adequate is not True or not isinstance(self.offline_test_reference, str) or not self.offline_test_reference.strip():
            raise ValueError("Adequacy and offline test evidence required")
        if datetime.fromisoformat(utc_stamp(self.offline_test_at)) > datetime.fromisoformat(utc_stamp(self.approved_at)):
            raise ValueError("Approval must follow offline testing")


def verify_fallback(snapshot, approval, plan, now):
    """Fail closed on stale readback, identity/plan drift, or incomplete approval."""
    def result(reason, fingerprint=None, baseline=None):
        return {"verified": reason == "verified", "reason": reason,
                "fingerprint": fingerprint, "baseline_portions": baseline,
                "native_schedule_changed": reason in ("schedule_changed", "baseline_changed", "timezone_changed"),
                "may_supplement": reason == "verified"}
    if not isinstance(approval, FallbackApproval):
        return result("approval_missing")
    try:
        canonical, baseline, fingerprint = canonical_schedule(snapshot)
        current = datetime.fromisoformat(utc_stamp(now))
        stamp = datetime.fromisoformat(utc_stamp(snapshot["timestamp"]))
        approved = datetime.fromisoformat(utc_stamp(approval.approved_at))
    except (ValueError, TypeError, KeyError, AttributeError):
        return result("native_schedule_unverified")
    if canonical["scheduled_limit"] is None:
        return result("native_schedule_unverified", fingerprint, baseline)
    if snapshot.get("device_id") != approval.device_id:
        return result("device_mismatch")
    if approved > current or not 0 <= (current-stamp).total_seconds() <= plan.max_evidence_age_seconds:
        return result("stale_or_future_evidence")
    if canonical["timezone"] != approval.timezone or approval.timezone != plan.timezone:
        return result("timezone_changed", fingerprint, baseline)
    if baseline != approval.baseline_portions or baseline != plan.baseline_portions:
        return result("baseline_changed", fingerprint, baseline)
    if fingerprint != approval.fingerprint or fingerprint != plan.native_schedule_fingerprint:
        return result("schedule_changed", fingerprint, baseline)
    return result("verified", fingerprint, baseline)
