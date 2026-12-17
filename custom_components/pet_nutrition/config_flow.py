"""UI setup; all feeder sources are observational."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.helpers import selector
from .const import DOMAIN, CONF_BOWL, CONF_CONSUMED, CONF_DISPENSED, CONF_WEIGHT, CONF_TARGET, CONF_ENERGY
from .mass import grams
from .configuration import SOURCE_KEYS, apply_sources, source_errors
from .advisory import MODES, operating_mode
from .alerts import settings
from .local_sources import LocalSources
from .sources import supports_meals
from .control_config import build_control_draft
from datetime import datetime, timezone
from homeassistant.helpers import device_registry as dr, entity_registry as er

class PetNutritionConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create one independent monitoring profile."""
    VERSION = 2

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            sources = [user_input[key] for key in (CONF_BOWL, CONF_CONSUMED, CONF_DISPENSED) if user_input.get(key)]
            if len(sources) != len(set(sources)):
                errors["base"] = "duplicate_sources"
            for key in (CONF_BOWL, CONF_CONSUMED, CONF_DISPENSED):
                if not (entity_id := user_input.get(key)):
                    continue
                state = self.hass.states.get(entity_id)
                if state is None or grams(state.state, state.attributes.get("unit_of_measurement")) is None:
                    errors[key] = "invalid_mass"
                if key != CONF_BOWL and state is not None and state.attributes.get("state_class") != "total_increasing":
                    errors[key] = "invalid_counter"
            if not errors:
                await self.async_set_unique_id(user_input[CONF_BOWL])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input[CONF_NAME], data=user_input, options={"operating_mode": "observation"})
        mass_selector = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
        schema = vol.Schema({
            vol.Required(CONF_NAME): str,
            vol.Required(CONF_BOWL): mass_selector,
            vol.Optional(CONF_CONSUMED): mass_selector,
            vol.Optional(CONF_DISPENSED): mass_selector,
            vol.Required(CONF_WEIGHT): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=200)),
            vol.Required(CONF_TARGET): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=200)),
            vol.Required(CONF_ENERGY): vol.All(vol.Coerce(float), vol.Range(min=1, max=1000)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        """Add independently verified optional sources without replacing history."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            proposed = {**{k: entry.data[k] for k in SOURCE_KEYS if k in entry.data}, **user_input}
            errors = source_errors(entry.data, proposed)
            for key in SOURCE_KEYS[1:]:
                entity_id = proposed.get(key)
                if not entity_id or entity_id == entry.data.get(key):
                    continue
                state = self.hass.states.get(entity_id)
                if state is None or grams(state.state, state.attributes.get("unit_of_measurement")) is None:
                    errors[key] = "invalid_mass"
                elif state.attributes.get("state_class") != "total_increasing":
                    errors[key] = "invalid_counter"
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=apply_sources(entry.data, proposed)
                )
        fields = {}
        for key in SOURCE_KEYS[1:]:
            if not entry.data.get(key):
                fields[vol.Optional(key)] = selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                )
        if not fields:
            return self.async_abort(reason="sources_configured")
        return self.async_show_form(
            step_id="reconfigure", data_schema=vol.Schema(fields), errors=errors
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return PetNutritionOptionsFlow()


class PetNutritionOptionsFlow(config_entries.OptionsFlow):
    """Observation settings and explicitly disarmed control-plan drafts."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["observation", "feeding_plan"])

    async def async_step_feeding_plan(self, user_input=None):
        errors = {}
        if user_input is not None:
            def target_matches(binding):
                device = dr.async_get(self.hass).async_get(binding.device_id)
                if device is None:
                    return False
                if binding.target_field == "entity_id":
                    row = er.async_get(self.hass).async_get(binding.target_value)
                    return row is not None and row.device_id == binding.device_id and row.disabled_by is None
                return True
            try:
                draft = build_control_draft(user_input,
                    now=datetime.now(timezone.utc).isoformat(),
                    action_exists=self.hass.services.has_service,
                    target_matches=target_matches)
                if draft["binding"]["domain"] == "button":
                    draft["button_registry_id"] = er.async_get(self.hass).async_get(user_input["button_entity"]).id
            except (ValueError, KeyError, TypeError, OverflowError):
                errors["base"] = "invalid_control_draft"
            else:
                return self.async_create_entry(title="", data={**self.config_entry.options,
                    "control_draft":draft})
        positive_int = vol.All(vol.Coerce(int), vol.Range(min=1))
        positive_mass = vol.All(vol.Coerce(float), vol.Range(min=0.001))
        return self.async_show_form(step_id="feeding_plan",errors=errors,data_schema=vol.Schema({
            vol.Required("device_id"): selector.DeviceSelector(),
            vol.Required("action_kind"): vol.In(["fixed_button","quantity_action"]),
            vol.Optional("button_entity"): selector.EntitySelector(selector.EntitySelectorConfig(domain="button")),
            vol.Optional("fixed_portions"): vol.All(vol.Coerce(int),vol.Range(min=1,max=5)),
            vol.Optional("quantity_action"): str,
            vol.Optional("portions_field"): str,
            vol.Required("action_reviewed"): bool,
            vol.Required("timezone", default=self.hass.config.time_zone): str,
            vol.Required("daily_meals"): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            vol.Optional("native_limit"): positive_int,
            vol.Required("fallback_adequate"): bool,
            vol.Required("offline_test_confirmed"): bool,
            vol.Required("offline_test_at"): str,
            vol.Required("offline_test_reference"): str,
            vol.Required("approval_expires_at"): str,
            vol.Required("daily_ceiling_portions"): positive_int,
            vol.Required("max_extra_per_command"): vol.All(vol.Coerce(int),vol.Range(min=1,max=5)),
            vol.Required("portion_upper_g"): positive_mass,
            vol.Required("approved_daily_dry_g"): positive_mass,
            vol.Required("refill_below_g"): positive_mass,
            vol.Required("bowl_ceiling_g"): positive_mass,
            vol.Required("max_evidence_age_seconds"): positive_int,
        }))


    async def async_step_observation(self, user_input=None):
        errors = {}
        if user_input is not None:
            source = user_input.get("meal_event_entity")
            if source and not supports_meals(self.hass.states.get(source)):
                errors["meal_event_entity"] = "invalid_meal_source"
            try:
                LocalSources(**{k: self.config_entry.data.get(k) for k in SOURCE_KEYS},
                    **{k: user_input.get(k) for k in ("animal_weight_entity", "healthy_entity", "native_enabled_entity")})
            except ValueError:
                errors["base"] = "invalid_local_mapping"
            if not errors:
                return self.async_create_entry(
                title="", data={**self.config_entry.options,
                                **{k: user_input.get(k) for k in ("animal_weight_entity", "healthy_entity", "native_enabled_entity")},
                                "notify_entity": user_input.get("notify_entity"),
                                "coverage_entity": user_input.get("coverage_entity"),
                                "meal_event_entity": user_input.get("meal_event_entity"),
                                "operating_mode": operating_mode(user_input), **settings(user_input)}
            )
        return self.async_show_form(
            step_id="observation", errors=errors,
            data_schema=vol.Schema({
                **{vol.Optional(k, **({"description": {"suggested_value": self.config_entry.options[k]}} if self.config_entry.options.get(k) else {})): selector.EntitySelector(selector.EntitySelectorConfig(domain=domain)) for k, domain in (("animal_weight_entity","sensor"),("healthy_entity","binary_sensor"),("native_enabled_entity","binary_sensor"))},
                **{vol.Optional(k, **({"description": {"suggested_value": self.config_entry.options[k]}} if self.config_entry.options.get(k) else {})): selector.EntitySelector(selector.EntitySelectorConfig(domain=domain)) for k, domain in (("notify_entity","notify"),("coverage_entity","sensor"),("meal_event_entity",["sensor","event"]))},
                vol.Required("operating_mode", default=operating_mode(self.config_entry.options)): vol.In(list(MODES)),
                vol.Required("notifications", default=settings(self.config_entry.options)["notifications"]): bool,
                vol.Required("bowl_stale_minutes", default=settings(self.config_entry.options)["bowl_stale_minutes"]): vol.All(vol.Coerce(int), vol.Range(min=1, max=10080)),
                vol.Required("weight_stale_days", default=settings(self.config_entry.options)["weight_stale_days"]): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
                vol.Required("cooldown_minutes", default=settings(self.config_entry.options)["cooldown_minutes"]): vol.All(vol.Coerce(int), vol.Range(min=1, max=10080))
            }),
        )
