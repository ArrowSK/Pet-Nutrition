"""Read-only advisory policy. No actuator interface or command generation."""
from .ledger import valid_mass

MODES = ("observation", "advisory", "supervised")


def operating_mode(options):
    """Unknown or legacy controlled modes fail closed."""
    mode = options.get("operating_mode")
    return mode if mode in MODES else "observation"


def advisory_status(options, daily, weight, *, storage_healthy=True):
    """Recommend review steps, not feeding quantities or calorie restrictions.

    Current data cannot establish complete consumption. Even if a caller
    supplies a complete flag, this release does not calculate feeding commands.
    """
    mode = operating_mode(options)
    result = {"mode": mode, "status": "observation_only", "reasons": [],
              "review_steps": [], "feeding_quantity_g": None,
              "calorie_budget_change": None, "requires_owner_review": True,
              "controlled_feeding_available": False}
    if mode == "observation":
        return result

    reasons, steps = result["reasons"], result["review_steps"]
    if not storage_healthy:
        reasons.append("storage_unavailable")
        steps.append("Restore reliable recording before reviewing the feeding plan.")
    budget = daily.get("budget_kcal")
    if not valid_mass(budget) or budget <= 0:
        reasons.append("budget_missing")
        steps.append("Enter the owner-approved calorie budget for today.")
    if daily.get("complete") is not True:
        reasons.append("intake_incomplete")
        steps.append("Review missing dry food, wet food and treat records; do not infer remaining allowance.")
    if daily.get("uncertain_events", 0):
        reasons.append("unreconciled_evidence")
        steps.append("Review unresolved feeder observations and data gaps.")
    if weight.get("rapid_loss_flag") is True:
        reasons.append("weight_threshold_exceeded")
        steps.append("Review measured weight and the approved plan with the veterinarian.")
    elif weight.get("rapid_loss_flag") is not False:
        reasons.append("weight_safety_unknown")
        steps.append("Review the weight history and owner-approved diagnostic threshold.")
    age = weight.get("days_since_observation")
    if not valid_mass(age) or age > options.get("weight_stale_days", 7):
        reasons.append("weight_stale")
        steps.append("Record a fresh measured body weight.")
    if reasons:
        result["status"] = "review_required"
    else:
        result["status"] = "owner_review_only"
        steps.append("Review the existing approved plan; this release does not recommend dispensing amounts.")
    return result
