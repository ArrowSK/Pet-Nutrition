"""Connect a saved, explicitly disarmed control draft to the HA lifecycle.

No service dispatch path is installed. Action schemas are not inferred from
service names; only the fixed button contract has a built-in schema review.
"""
import logging
from datetime import datetime, timezone
from homeassistant.helpers import device_registry as dr, entity_registry as er
from .feeding import FeedingPlan
from .feeding_adapter import AtomicBinding
from .fallback import FallbackApproval
from .manual_fallback import ManualFallback
from .local_sources import LocalSources
from .feeding_evidence import LocalEvidenceProvider
from .control_runtime import ControlRuntime
from .configuration import SOURCE_KEYS

_LOGGER = logging.getLogger(__name__)


def binding_status(hass, binding):
    if dr.async_get(hass).async_get(binding.device_id) is None:
        return "device_missing"
    if not hass.services.has_service(binding.domain, binding.service):
        return "action_missing"
    if (binding.domain,binding.service) != ("button","press"):
        return "quantity_action_schema_unverified"
    row = er.async_get(hass).async_get(binding.target_value)
    if row is None or row.device_id != binding.device_id or row.disabled_by is not None:
        return "button_target_unverified"
    state = hass.states.get(binding.target_value)
    if state is None or state.state in {"unavailable","unknown"}:
        return "button_unavailable"
    return "fixed_button_schema_known"


def local_state(hass, entity):
    state = hass.states.get(entity)
    if state is None:
        return None
    return {"state":state.state,"unit":state.attributes.get("unit_of_measurement"),
            "state_class":state.attributes.get("state_class"),
            "timestamp":state.last_updated.isoformat()}


async def start_control(hass, entry, observation):
    observation.control = None
    observation.control_status = {"configured":False,"armed":False,"can_arm":False,
                                  "reason":"control_plan_missing"}
    draft = entry.options.get("control_draft")
    if not draft:
        return
    runtime = None
    try:
        if draft.get("schema") != 1 or draft.get("source") != "owner_declared":
            raise ValueError("Invalid control draft")
        binding = AtomicBinding(**draft["binding"])
        plan = FeedingPlan(**draft["plan"])
        fallback_data = draft["fallback"]
        approval = FallbackApproval(**fallback_data["approval"])
        fallback = ManualFallback(approval, fallback_data["expires_at"],
                                  fallback_data["native_schedule"])
        sources = LocalSources(**{k:entry.data.get(k) for k in SOURCE_KEYS},
            **{k:entry.options.get(k) for k in ("animal_weight_entity","healthy_entity","native_enabled_entity")})
        provider = LocalEvidenceProvider(device_id=binding.device_id,sources=sources,
            read_state=lambda entity:local_state(hass,entity),
            declared_schedule=fallback.native_schedule,
            clock=lambda:datetime.now(timezone.utc).isoformat(),
            max_age_seconds=plan.max_evidence_age_seconds)
        async def disabled_dispense(portions):
            raise RuntimeError("Physical dispensing disabled in development build")
        runtime = ControlRuntime(hass,entry.entry_id,binding.device_id,
            interval_seconds=300,guard_seconds=120,read_evidence=provider,
            dispense=disabled_dispense,channels={},reminder_seconds=3600)
        await runtime.start()
        if runtime.scheduler.plan != plan or runtime.scheduler.approval != approval:
            await runtime.configure(plan,approval)
        observation.control = runtime
        observation.control_status = {"configured":True,"armed":False,"can_arm":False,
            "reason":"local_accounting_coverage_unverified",
            "action_status":binding_status(hass,binding),
            "fallback":fallback.status(datetime.now(timezone.utc).isoformat()),
            "baseline_portions":plan.baseline_portions,
            "daily_ceiling_portions":plan.daily_ceiling_portions,
            "supplemental_ceiling_portions":plan.daily_ceiling_portions-plan.baseline_portions}
    except Exception:
        if runtime is not None:
            await runtime.stop()
        observation.control = None
        observation.control_status = {"configured":True,"armed":False,"can_arm":False,
                                      "reason":"control_setup_failed"}
        _LOGGER.exception("Control draft unavailable; observation remains active")


async def stop_control(observation):
    if getattr(observation,"control",None) is not None:
        await observation.control.stop()
        observation.control = None
