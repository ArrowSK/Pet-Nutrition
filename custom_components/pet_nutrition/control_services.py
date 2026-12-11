"""Admin-only disarm and explicit gated arming request."""
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from .const import DOMAIN


def register_control_services(hass):
    for name in ("arm_control","disarm_control"):
        if hass.services.has_service(DOMAIN,name):
            continue
        async def handler(call, operation=name):
            user = await hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
            if user is None or not user.is_admin:
                raise HomeAssistantError("An authenticated administrator is required")
            entry = hass.config_entries.async_get_entry(call.data["entry_id"])
            observation = getattr(entry,"runtime_data",None)
            if entry is None or entry.domain != DOMAIN or observation is None or not observation.active:
                raise HomeAssistantError("Pet Nutrition entry not loaded")
            runtime = getattr(observation,"control",None)
            if runtime is None or not runtime.active:
                raise HomeAssistantError("Control runtime unavailable")
            if operation == "disarm_control":
                await runtime.disarm()
                observation.control_status["reason"] = "disarmed"
                return
            if not await runtime.arm():
                raise HomeAssistantError("Arming blocked: independent evidence and release validation incomplete")
        hass.services.async_register(DOMAIN,name,handler,
            schema=vol.Schema({vol.Required("entry_id"):cv.string}))
