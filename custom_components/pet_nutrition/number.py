"""Restorable manual body weight observation; no actuator controls."""
from homeassistant.components.number import RestoreNumber, NumberDeviceClass, NumberMode
from homeassistant.const import UnitOfMass
from .const import CONF_WEIGHT, CONF_TARGET, CONF_ENERGY

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        PetNumber(entry, CONF_WEIGHT, "Body weight", 0.1, 200, 0.01, UnitOfMass.KILOGRAMS, NumberDeviceClass.WEIGHT),
        PetNumber(entry, CONF_TARGET, "Target weight", 0.1, 200, 0.01, UnitOfMass.KILOGRAMS, NumberDeviceClass.WEIGHT),
        PetNumber(entry, CONF_ENERGY, "Dry energy density", 1, 1000, 0.1, "kcal/100 g", None),
    ])

class PetNumber(RestoreNumber):
    """Persist manual observations and owner-selected targets."""
    _attr_mode = NumberMode.BOX
    _attr_should_poll = False

    def __init__(self, entry, key, name, minimum, maximum, step, unit, device_class):
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = f"{entry.title} {name}"
        self._attr_native_value = entry.data[key]
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None:
            value = last.native_value
            if value is not None and self.native_min_value <= value <= self.native_max_value:
                self._attr_native_value = value

    async def async_set_native_value(self, value):
        if not self.native_min_value <= value <= self.native_max_value:
            raise ValueError("Value outside supported range")
        self._attr_native_value = value
        self.async_write_ha_state()
