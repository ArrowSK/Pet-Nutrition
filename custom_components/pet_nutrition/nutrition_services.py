"""Explicit owner logging services. No feeder commands or dietary automation."""
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from .const import DOMAIN
from datetime import datetime, timezone
from .ledger import utc_stamp

SCHEMAS = {
    "correct_meal": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Required("correction_id"): cv.string,
        vol.Required("meal_id"): cv.string,
        vol.Required("grams"): vol.Coerce(float),
        vol.Required("reason"): cv.string,
        vol.Required("timestamp"): cv.string,
    }),
    "export_daily_csv": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Required("start"): cv.string,
        vol.Required("end"): cv.string,
    }),
    "record_weight": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Required("observation_id"): cv.string,
        vol.Required("kg"): vol.Coerce(float),
        vol.Required("timestamp"): cv.string,
    }),
    "set_weight_loss_limit": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Optional("pct_week", default=None): vol.Any(None, vol.Coerce(float)),
    }),
    "add_food_profile": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Required("profile_id"): cv.string,
        vol.Required("name"): cv.string,
        vol.Required("food_type"): vol.In(["dry", "wet", "treat"]),
        vol.Required("kcal_per_100g"): vol.Coerce(float),
    }),
    "log_food": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Required("meal_id"): cv.string,
        vol.Required("profile_id"): cv.string,
        vol.Required("grams"): vol.Coerce(float),
        vol.Required("timestamp"): cv.string,
    }),
    "set_daily_budget": vol.Schema({
        vol.Required("entry_id"): cv.string,
        vol.Required("day"): cv.string,
        vol.Optional("kcal", default=None): vol.Any(None, vol.Coerce(float)),
    }),
}

METHODS = {"correct_meal": "correct_meal", "export_daily_csv": "export_daily_csv",
           "record_weight": "record", "set_weight_loss_limit": "set_loss_limit",
           "add_food_profile": "add_profile", "log_food": "log_meal",
           "set_daily_budget": "set_budget"}


def register_services(hass):
    for service, schema in SCHEMAS.items():
        if hass.services.has_service(DOMAIN, service):
            continue

        async def handler(call, method=METHODS[service]):
            data = dict(call.data)
            entry = hass.config_entries.async_get_entry(data.pop("entry_id"))
            runtime = getattr(entry, "runtime_data", None)
            if entry is None or entry.domain != DOMAIN or runtime is None or not runtime.active:
                raise HomeAssistantError("Pet Nutrition entry is not loaded")
            try:
                if method == "export_daily_csv":
                    return {"csv": await runtime.export_daily(data["start"], data["end"])}
                if method == "correct_meal":
                    if datetime.fromisoformat(utc_stamp(data["timestamp"])) > datetime.now(timezone.utc):
                        raise ValueError("Correction cannot be in the future")
                    await runtime.update_nutrition(method, data)
                elif method == "record":
                    if datetime.fromisoformat(utc_stamp(data["timestamp"])) > datetime.now(timezone.utc):
                        raise ValueError("Weight observation cannot be in the future")
                    await runtime.update_weight(method, data)
                elif method == "set_loss_limit":
                    await runtime.update_weight(method, data)
                else:
                    if method == "log_meal" and datetime.fromisoformat(utc_stamp(data["timestamp"])) > datetime.now(timezone.utc):
                        raise ValueError("Meal observation cannot be in the future")
                    await runtime.update_nutrition(method, data)
            except ValueError as exc:
                raise HomeAssistantError(str(exc)) from exc

        hass.services.async_register(DOMAIN, service, handler, schema=schema,
                                     supports_response=SupportsResponse.ONLY if service == "export_daily_csv" else SupportsResponse.NONE)
