"""Offline controlled-feeding view and validated draft settings.

No HA entities, services, timers or actuator actions are registered here.
"""
from dataclasses import asdict
from datetime import datetime
from .feeding import FeedingPlan, UNRESOLVED
from .fallback import FallbackApproval
from .ledger import utc_stamp


def draft_settings(plan, approval, *, device_id, evaluation_interval_seconds,
                   native_guard_seconds, notification_channels, reminder_seconds):
    """Validate an explicit draft; never save, arm or change the device."""
    if not isinstance(plan, FeedingPlan) or not isinstance(approval, FallbackApproval):
        raise ValueError("Explicit plan and fallback approval required")
    if (approval.device_id != device_id or approval.fingerprint != plan.native_schedule_fingerprint
            or approval.baseline_portions != plan.baseline_portions or approval.timezone != plan.timezone):
        raise ValueError("Plan and fallback approval mismatch")
    for value in (evaluation_interval_seconds, native_guard_seconds, reminder_seconds):
        if type(value) is not int or value <= 0:
            raise ValueError("Explicit positive timing parameters required")
    if native_guard_seconds >= 43200:
        raise ValueError("Native meal exclusion window must be below 12 hours")
    if (not isinstance(notification_channels, (list, tuple))
            or any(not isinstance(x, str) or x not in {"local", "companion", "telegram"} for x in notification_channels)
            or len(set(notification_channels)) != len(notification_channels)):
        raise ValueError("Invalid notification channel selection")
    return {"schema": 1, "device_id": device_id, "plan": asdict(plan),
            "approval": asdict(approval), "evaluation_interval_seconds": evaluation_interval_seconds,
            "native_guard_seconds": native_guard_seconds,
            "notification_channels": list(notification_channels), "reminder_seconds": reminder_seconds,
            "armed": False, "runtime_available": False}


def control_summary(*, scheduler=None, fallback=None, now=None):
    """Presentation model; unknown quantities remain None, not zero."""
    result = {"runtime_available": False, "mode": "development_preview", "armed": False,
              "fallback_verified": None, "baseline_portions": None,
              "daily_ceiling_portions": None, "supplemental_ceiling_portions": None,
              "attempted_today_portions": None, "confirmed_today_portions": None,
              "remaining_supplemental_portions": None, "pending_commands": None,
              "reason": "runtime_not_connected", "history": []}
    if scheduler is None:
        return result
    # A scheduler object by itself is not evidence that production runtime exists.
    result["reason"] = scheduler.last_status.get("reason", "unknown")
    if scheduler.plan is None:
        return result
    plan = scheduler.plan
    result.update(baseline_portions=plan.baseline_portions,
                  daily_ceiling_portions=plan.daily_ceiling_portions,
                  supplemental_ceiling_portions=plan.daily_ceiling_portions-plan.baseline_portions)
    if fallback is not None:
        result["fallback_verified"] = fallback.get("verified") is True
    rows = scheduler.controller.records
    result["pending_commands"] = sum(row["status"] in UNRESOLVED for row in rows.values())
    result["history"] = [{"request_id": key, "timestamp": row["timestamp"],
                           "portions": row["portions"], "status": row["status"]}
                          for key,row in sorted(rows.items(),
                          key=lambda item: datetime.fromisoformat(utc_stamp(item[1]["timestamp"])), reverse=True)[:20]]
    if now is not None:
        from zoneinfo import ZoneInfo
        day = datetime.fromisoformat(utc_stamp(now)).astimezone(ZoneInfo(plan.timezone)).date().isoformat()
        today = [r for r in rows.values() if r["day"] == day]
        result["attempted_today_portions"] = sum(r["portions"] for r in today)
        result["confirmed_today_portions"] = sum(r["portions"] for r in today if r["status"] == "confirmed")
    # Remaining allowance cannot be computed without complete external accounting.
    return result
