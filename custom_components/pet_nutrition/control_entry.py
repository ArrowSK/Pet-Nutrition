"""Connect a saved, explicitly disarmed control draft to the HA lifecycle.

Only supervised fixed buttons may dispatch. Action schemas are not inferred from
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
from .readiness import budget_review, verified_inputs
from .delivery import channels
from .feeding import UNRESOLVED, decision
from .feeding_adapter import AtomicDispensingAdapter
import asyncio

_LOGGER = logging.getLogger(__name__)


def binding_status(hass, binding):
    if dr.async_get(hass).async_get(binding.device_id) is None:
        return "device_missing"
    if not hass.services.has_service(binding.domain, binding.service):
        return "action_missing"
    if (binding.domain, binding.service) != ("button", "press"):
        return "quantity_action_schema_unverified"
    row = er.async_get(hass).async_get(binding.target_value)
    if row is None or row.device_id != binding.device_id or row.disabled_by is not None:
        return "button_target_unverified"
    state = hass.states.get(binding.target_value)
    if state is None or state.state in {"unavailable", "unknown"}:
        return "button_unavailable"
    return "fixed_button_schema_known"


def local_state(hass, entity):
    state = hass.states.get(entity)
    if state is None:
        return None
    return {
        "state": state.state,
        "unit": state.attributes.get("unit_of_measurement"),
        "state_class": state.attributes.get("state_class"),
        "timestamp": state.last_reported.isoformat(),
    }


async def start_control(hass, entry, observation):
    observation.control = None
    observation.control_status = {
        "configured": False,
        "armed": False,
        "can_arm": False,
        "reason": "control_plan_missing",
    }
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
        fallback = ManualFallback(
            approval, fallback_data["expires_at"], fallback_data["native_schedule"]
        )
        sources = LocalSources(
            **{k: entry.data.get(k) for k in SOURCE_KEYS},
            **{
                k: entry.options.get(k)
                for k in (
                    "animal_weight_entity",
                    "healthy_entity",
                    "native_enabled_entity",
                )
            },
        )
        provider = LocalEvidenceProvider(
            device_id=binding.device_id,
            sources=sources,
            read_state=lambda entity: local_state(hass, entity),
            declared_schedule=fallback.native_schedule,
            clock=lambda: datetime.now(timezone.utc).isoformat(),
            max_age_seconds=plan.max_evidence_age_seconds,
        )
        coverage = entry.options.get("coverage_entity")

        def flag(entity, now):
            state = hass.states.get(entity) if entity else None
            if (
                state is None
                or not 0
                <= (now - state.last_reported).total_seconds()
                <= plan.max_evidence_age_seconds
            ):
                return None
            return {"on": True, "off": False}.get(state.state)

        def approved_button():
            if binding_status(hass, binding) != "fixed_button_schema_known":
                return False
            row = er.async_get(hass).async_get(binding.target_value)
            return row is not None and row.id == draft.get("button_registry_id")

        async def inputs():
            now = datetime.now(timezone.utc)
            if (
                not observation.active
                or observation.failed
                or not approved_button()
                or not runtime.active
                or runtime.router.failed
                or not runtime.channels
                or entry.options.get("operating_mode") != "supervised"
                or not coverage
                or entry.options.get("control_draft") != draft
                or hass.config.time_zone != plan.timezone
            ):
                raise ValueError("control_unavailable")
            await provider()
            for entity in (sources.healthy_entity, sources.native_enabled_entity):
                if entity and flag(entity, now) is not True:
                    raise ValueError("feeder_state_unknown")
            state = hass.states.get(coverage)
            if (
                state is None
                or state.state != "verified"
                or not 0
                <= (now - state.last_reported).total_seconds()
                <= plan.max_evidence_age_seconds
            ):
                raise ValueError("accounting_unknown")
            report = dict(state.attributes)
            if report.get("plan_id") != plan.plan_id:
                raise ValueError("plan_mismatch")
            day = observation.history.day(now.isoformat())
            review = budget_review(
                observation.daily(day),
                observation.energy_density,
                observation.weight.summary(now.isoformat(), plan.timezone),
                plan,
            )
            return verified_inputs(
                now.isoformat(),
                fallback,
                plan,
                report,
                provider.last_observations["bowl_entity"],
                review,
            )

        async def invoke(domain, service, data):
            # Recheck after the durable reservation. No arbitrary service names.
            now, evidence, reason = await runtime.scheduler._read()
            records = runtime.scheduler.controller.records
            pending = [row for row in records.values() if row["status"] in UNRESOLVED]
            if (
                domain != "button"
                or service != "press"
                or reason != "verified"
                or not runtime.scheduler.armed
                or len(pending) != 1
                or pending[0]["status"] != "reserved"
                or pending[0]["day"] != evidence.day
                or not approved_button()
                or observation.lock.locked()
            ):
                return False
            previous = {
                key: row for key, row in records.items() if row is not pending[0]
            }
            result = decision(plan, evidence, previous, now.isoformat(), armed=True)
            if result["portions"] != binding.fixed_portions:
                return False
            await hass.services.async_call("button", "press", data, blocking=True)
            return True

        adapter = AtomicDispensingAdapter(
            binding,
            available=hass.services.has_service,
            invoke=invoke,
            timeout_seconds=15,
            ownership_lock=asyncio.Lock(),
        )
        runtime = ControlRuntime(
            hass,
            entry.entry_id,
            binding.device_id,
            interval_seconds=300,
            guard_seconds=120,
            read_evidence=inputs,
            dispense=adapter,
            channels=channels(hass, entry),
            reminder_seconds=3600,
        )
        await runtime.start()
        if runtime.scheduler.plan != plan or runtime.scheduler.approval != approval:
            await runtime.configure(plan, approval)
        observation.control = runtime
        observation.control_status = {
            "configured": True,
            "armed": False,
            "can_arm": False,
            "reason": "local_accounting_coverage_unverified",
            "action_status": binding_status(hass, binding),
            "fallback": fallback.status(datetime.now(timezone.utc).isoformat()),
            "plan_id": plan.plan_id,
            "baseline_portions": plan.baseline_portions,
            "daily_ceiling_portions": plan.daily_ceiling_portions,
            "supplemental_ceiling_portions": plan.daily_ceiling_portions
            - plan.baseline_portions,
        }

        async def refresh(now):
            healthy = flag(sources.healthy_entity, now)
            enabled = flag(sources.native_enabled_entity, now)
            approval_state = fallback.status(now.isoformat(), native_enabled=enabled)
            pending = [
                key
                for key, row in runtime.scheduler.controller.records.items()
                if row["status"] in UNRESOLVED
            ]
            reason = "independent_evidence_missing"
            ready = False
            if observation.failed:
                reason = "storage_failure"
            elif not approval_state["approval_current"]:
                reason = "approval_missing"
            elif enabled is False:
                reason = "schedule_changed"
            elif pending:
                reason = "unresolved_command"
            elif coverage and entry.options.get("operating_mode") == "supervised":
                try:
                    current, evidence, reason = await runtime.scheduler._read()
                    if evidence is not None:
                        check = decision(
                            plan,
                            evidence,
                            runtime.scheduler.controller.records,
                            current.isoformat(),
                            armed=True,
                        )
                        reason = check["reason"]
                        ready = (
                            reason == "eligible"
                            and check["portions"] == binding.fixed_portions
                        )
                        approval_state["live_schedule_verified"] = True
                except (ValueError, KeyError, TypeError, AttributeError):
                    reason = "evidence_unavailable"
            status = observation.control_status
            status.update(
                reason=reason,
                armed=runtime.scheduler.armed,
                can_arm=ready and not runtime.scheduler.armed,
                fallback=approval_state,
                pending_requests=pending,
                action_status=binding_status(hass, binding),
                feeder_healthy=healthy,
                journal_size=len(runtime.scheduler.controller.records),
            )
            resolved = {"feeder_fault"} if healthy is True else set()
            if approval_state["live_schedule_verified"] and enabled is not False:
                resolved.update(
                    ("fallback_unknown", "fallback_changed", "evidence_stale")
                )
            return status, {"healthy": healthy}, resolved

        runtime.refresh = refresh
        if (
            entry.options.get("operating_mode") == "supervised"
            and coverage
            and draft.get("button_registry_id")
            and binding.domain == "button"
        ):
            runtime.activation = observation.control_status
        await refresh(datetime.now(timezone.utc))
    except Exception:
        if runtime is not None:
            await runtime.stop()
        observation.control = None
        observation.control_status = {
            "configured": True,
            "armed": False,
            "can_arm": False,
            "reason": "control_setup_failed",
        }
        _LOGGER.exception("Control draft unavailable; observation remains active")


async def stop_control(observation):
    if getattr(observation, "control", None) is not None:
        await observation.control.stop()
        observation.control = None
