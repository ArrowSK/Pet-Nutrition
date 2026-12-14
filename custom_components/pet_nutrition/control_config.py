"""Owner-reviewed manufacturer-independent configuration drafts.

Saving a draft never dispatches, arms or changes native feeder settings.
"""
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from .feeding import FeedingPlan
from .feeding_adapter import AtomicBinding
from .fallback import FallbackApproval, canonical_schedule
from .manual_fallback import ManualFallback
from .ledger import utc_stamp


def build_control_draft(data, *, now, action_exists, target_matches):
    """Validate explicit values and currently available action/target metadata."""
    now = utc_stamp(now)
    device_id = data["device_id"]
    kind = data["action_kind"]
    if kind == "fixed_button":
        binding = AtomicBinding(device_id, "button", "press",
            target_field="entity_id", target_value=data["button_entity"],
            fixed_portions=data["fixed_portions"])
    elif kind == "quantity_action":
        domain, service = data["quantity_action"].split(".")
        binding = AtomicBinding(device_id, domain, service,
            portions_field=data["portions_field"])
    else:
        raise ValueError("Unsupported action kind")
    if action_exists(binding.domain, binding.service) is not True:
        raise ValueError("Action unavailable")
    if target_matches(binding) is not True:
        raise ValueError("Target ownership not established")
    # Daily schedule is owner-declared, never fetched or written by this flow.
    slots = []
    for line in data["daily_meals"].splitlines():
        if not line.strip():
            continue
        time, portions = line.strip().split()
        slots.append({"time":time,"portions":int(portions),
                      "enabled":True,"repeat":"1,2,3,4,5,6,7"})
    schedule = {"device_id":device_id,"mode":"Scheduled","enabled":True,
                "timezone":data["timezone"],"scheduled_limit":data.get("native_limit"),
                "slots":slots,"timestamp":now}
    _, baseline, digest = canonical_schedule(schedule)
    if data["fallback_adequate"] is not True or data["offline_test_confirmed"] is not True:
        raise ValueError("Explicit fallback adequacy and offline test required")
    approval = FallbackApproval(device_id,digest,baseline,data["timezone"],now,
        data["offline_test_at"],data["offline_test_reference"],True)
    fallback = ManualFallback(approval,data["approval_expires_at"],schedule)
    # Bind approval to the entire draft, not merely a display name.
    identity = hashlib.sha256(json.dumps({"input":data,"timestamp":now},
        sort_keys=True,separators=(",",":")).encode()).hexdigest()
    plan = FeedingPlan(identity,data["timezone"],digest,baseline,
        data["daily_ceiling_portions"],data["max_extra_per_command"],
        data["portion_upper_g"],data["approved_daily_dry_g"],data["refill_below_g"],
        data["bowl_ceiling_g"],data["max_evidence_age_seconds"])
    if binding.fixed_portions is not None and plan.max_extra_per_command != binding.fixed_portions:
        raise ValueError("Maximum command must equal fixed action quantity")
    if data["action_reviewed"] is not True:
        raise ValueError("Explicit action semantics review required")
    return {"schema":1,"binding":asdict(binding),"plan":asdict(plan),
            "fallback":asdict(fallback),"source":"owner_declared",
            "armed":False,"runtime_available":False}


def readiness(draft):
    if not draft:
        return {"configured":False,"armed":False,"can_arm":False,
                "reason":"control_plan_missing"}
    return {"configured":True,"armed":False,"can_arm":False,
            "reason":"runtime_validation_required"}
