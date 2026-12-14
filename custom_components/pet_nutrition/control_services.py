"""Admin-only disarm and explicit gated arming request."""

from datetime import datetime
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from .const import DOMAIN


def register_control_services(hass):
    for name in ("arm_control", "disarm_control", "reconcile_control"):
        if hass.services.has_service(DOMAIN, name):
            continue

        async def handler(call, operation=name):
            user = (
                await hass.auth.async_get_user(call.context.user_id)
                if call.context.user_id
                else None
            )
            if user is None or not user.is_admin:
                raise HomeAssistantError("An authenticated administrator is required")
            entry = hass.config_entries.async_get_entry(call.data["entry_id"])
            observation = getattr(entry, "runtime_data", None)
            if (
                entry is None
                or entry.domain != DOMAIN
                or observation is None
                or not observation.active
            ):
                raise HomeAssistantError("Pet Nutrition entry not loaded")
            runtime = getattr(observation, "control", None)
            if runtime is None or not runtime.active:
                raise HomeAssistantError("Control runtime unavailable")
            if operation == "reconcile_control":
                async with runtime.lock:
                    if not runtime.active:
                        raise HomeAssistantError("Control is inactive")
                    try:
                        await runtime.scheduler.reconcile(
                            call.data["request_id"],
                            physically_confirmed=call.data["physically_confirmed"],
                            evidence_note=call.data["evidence_note"],
                            timestamp=runtime.clock(),
                        )
                    except (KeyError, ValueError) as exc:
                        raise HomeAssistantError(
                            "Invalid request or verification"
                        ) from exc
                    await runtime.refresh(datetime.fromisoformat(runtime.clock()))
                return
            if operation == "disarm_control":
                await runtime.disarm()
                observation.control_status.update(reason="disarmed", armed=False)
                return
            if call.data.get("confirm_one_attempt") is not True:
                raise HomeAssistantError("Explicit confirmation required")
            if not await runtime.arm():
                raise HomeAssistantError(
                    "Arming blocked. Check the supervised control status and evidence."
                )

        fields = {vol.Required("entry_id"): cv.string}
        if name == "arm_control":
            fields[vol.Required("confirm_one_attempt")] = bool
        if name == "reconcile_control":
            fields.update(
                {
                    vol.Required("request_id"): cv.string,
                    vol.Required("physically_confirmed"): bool,
                    vol.Required("evidence_note"): cv.string,
                }
            )
        hass.services.async_register(DOMAIN, name, handler, schema=vol.Schema(fields))
