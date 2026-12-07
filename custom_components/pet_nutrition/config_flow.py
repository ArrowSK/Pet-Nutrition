"""UI setup; all feeder sources are observational."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.helpers import selector
from .const import DOMAIN, CONF_BOWL, CONF_CONSUMED, CONF_DISPENSED, CONF_WEIGHT, CONF_TARGET, CONF_ENERGY
from .mass import grams

class PetNutritionConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create one independent monitoring profile."""
    VERSION = 1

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
                return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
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
