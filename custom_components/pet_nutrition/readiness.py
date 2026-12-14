"""Conservative planning and independent local evidence for supervised control."""

from datetime import datetime
from zoneinfo import ZoneInfo
from .ledger import valid_mass, utc_stamp
from .feeding import FeedingEvidence
from .fallback import verify_fallback


def budget_review(daily, density, weight, plan=None):
    """Express a partial log balance in dry-food units, never as a serving."""
    result = {
        "dry_equivalent_g": None,
        "control_ceiling_g": None,
        "reason": "missing_budget_or_density",
    }
    budget = daily.get("budget_kcal")
    if not all(valid_mass(v) and v > 0 for v in (budget, density)):
        return result
    kcal = daily["logged_kcal"]
    if daily["logged_kcal_subtotal"] is not None:
        result["dry_equivalent_g"] = round(
            max(0, budget - daily["logged_kcal_subtotal"]) * 100 / density, 2
        )
    if weight.get("rapid_loss_flag") is not False:
        result["reason"] = "weight_review_required"
    elif plan is None:
        result["reason"] = "plan_missing"
    else:
        # Reserve all logged meals, even if some dry food may also be counted
        # in independent additions. Overlap can only reduce extras.
        cap = min(
            plan.approved_daily_dry_g,
            max(0, budget - sum(v or 0 for v in kcal.values())) * 100 / density,
        )
        result["control_ceiling_g"] = cap
        result["reason"] = (
            "baseline_budget_conflict"
            if cap < plan.portion_upper_g * plan.baseline_portions
            else "partial_logs"
        )
    return result


def verified_inputs(now, fallback, plan, report, bowl, review):
    """Reject declarations, stale snapshots and missing upper bounds."""
    if not isinstance(report, dict) or not valid_mass(bowl):
        raise ValueError("evidence_unavailable")
    current = datetime.fromisoformat(utc_stamp(now))
    day = current.astimezone(ZoneInfo(plan.timezone)).date().isoformat()
    if not fallback.status(now)["approval_current"]:
        raise ValueError("approval_missing")
    snapshot = report["schedule"]
    check = verify_fallback(snapshot, fallback.approval, plan, now)
    if not check["verified"]:
        raise ValueError(check["reason"])
    if report["device_id"] != fallback.approval.device_id or report["day"] != day:
        raise ValueError("device_or_day_mismatch")
    stamp = datetime.fromisoformat(utc_stamp(report["timestamp"]))
    if (
        not 0 <= (current - stamp).total_seconds() <= plan.max_evidence_age_seconds
        or stamp.astimezone(ZoneInfo(plan.timezone)).date().isoformat() != day
    ):
        raise ValueError("stale_evidence")
    if not all(
        report.get(k) is True
        for k in (
            "all_additions_covered",
            "continuous",
            "non_dry_logs_complete",
            "healthy",
            "supervision_completed",
        )
    ):
        raise ValueError("prerequisites_missing")
    mass, count = (
        report["external_extra_grams_upper"],
        report["external_extra_portions_upper"],
    )
    if not valid_mass(mass) or type(count) is not int or count < 0:
        raise ValueError("accounting_unknown")
    if review["reason"] != "partial_logs":
        raise ValueError(review["reason"])
    # Deduct nutritional headroom already used, preserving the original plan.
    reserved = max(0, plan.approved_daily_dry_g - review["control_ceiling_g"])
    return snapshot, FeedingEvidence(
        utc_stamp(report["timestamp"]),
        day,
        check["fingerprint"],
        True,
        True,
        True,
        True,
        True,
        True,
        bowl,
        count,
        mass + reserved,
    )
