"""Mirror explicitly selected sources, without writing to feeder."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfMass
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from .const import CONF_BOWL, CONF_CONSUMED, CONF_DISPENSED
from .mass import grams

async def async_setup_entry(hass, entry, async_add_entities):
    """Expose available mass measurements."""
    definitions = ((CONF_BOWL, "Bowl mass", SensorStateClass.MEASUREMENT),
                   (CONF_CONSUMED, "Consumed total", SensorStateClass.TOTAL_INCREASING),
                   (CONF_DISPENSED, "Dispensed total", SensorStateClass.TOTAL_INCREASING))
    async_add_entities([MassMirror(entry, key, name, state_class)
                        for key, name, state_class in definitions if entry.data.get(key)])

class MassMirror(SensorEntity):
    """Read-only HA source mirror, normalized to grams."""
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS

    def __init__(self, entry, key, name, state_class):
        self._source = entry.data[key]
        self._attr_name = f"{entry.title} {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_state_class = state_class
        self._attr_available = False

    @callback
    def _read(self):
        state = self.hass.states.get(self._source)
        value = None
        if state is not None:
            if self._attr_state_class != SensorStateClass.TOTAL_INCREASING or state.attributes.get("state_class") == "total_increasing":
                value = grams(state.state, state.attributes.get("unit_of_measurement"))
        self._attr_native_value = value
        self._attr_available = value is not None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_state_change_event(self.hass, [self._source], self._changed))
        self._read()

    @callback
    def _changed(self, event):
        self._read()
        self.async_write_ha_state()
