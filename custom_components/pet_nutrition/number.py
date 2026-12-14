"""Restorable manual body weight observation; no actuator controls."""
from datetime import datetime, timezone
from uuid import uuid4
from homeassistant.components.number import RestoreNumber, NumberDeviceClass, NumberMode
from homeassistant.const import UnitOfMass
from .const import CONF_WEIGHT, CONF_TARGET, CONF_ENERGY

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DiaryField(entry,k,f) for k in ("wet","treat") for f in ("grams","density")])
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
        self.entry = entry
        self.key = key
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

        # Existing restored/configured values remain visible, but are never
        # silently inserted as historical observations with invented timestamps.
        history = self.entry.runtime_data.weight
        if self.key == CONF_ENERGY:
            self.entry.runtime_data.energy_density = self._attr_native_value
        if self.key == CONF_WEIGHT and history.latest() is not None:
            self._attr_native_value = history.latest()["kg"]
        elif self.key == CONF_TARGET:
            if history.target_kg is None:
                # The existing owner-entered target is a setting, not a weigh-in.
                await self.entry.runtime_data.update_weight(
                    "set_target", {"kg": self._attr_native_value})
            else:
                self._attr_native_value = history.target_kg

    async def async_set_native_value(self, value):
        if not self.native_min_value <= value <= self.native_max_value:
            raise ValueError("Value outside supported range")
        if self.key == CONF_WEIGHT:
            await self.entry.runtime_data.update_weight("record", {
                "observation_id": str(uuid4()), "kg": value,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        elif self.key == CONF_TARGET:
            await self.entry.runtime_data.update_weight("set_target", {"kg": value})
        self._attr_native_value = value
        if self.key == CONF_ENERGY:
            self.entry.runtime_data.energy_density = value
        self.async_write_ha_state()


class DiaryField(RestoreNumber):
    """Only density is restored. A pending serving never survives restart."""
    _attr_should_poll=False
    _attr_mode=NumberMode.BOX
    _attr_native_step=0.1
    _attr_native_max_value=1000
    _attr_native_min_value=0

    def __init__(self,entry,kind,field):
        self.entry=entry
        self.field=field
        self.key=f"{kind}_{field}"
        self._attr_unique_id=f"{entry.entry_id}_{self.key}"
        self._attr_name=f"{entry.title} {kind.title()} food {field}"
        self._attr_native_unit_of_measurement="g" if field=="grams" else "kcal/100 g"
        self._attr_native_value=0

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self.field=="density":
            last=await self.async_get_last_number_data()
            if last and last.native_value is not None and 0<last.native_value<=1000:
                self._attr_native_value=last.native_value
        self.entry.runtime_data.diary[self.key]=self
        self.async_on_remove(lambda:self.entry.runtime_data.diary.pop(self.key,None))

    async def async_set_native_value(self,value):
        if not 0<=value<=1000:
            raise ValueError("Invalid food input")
        async with self.entry.runtime_data.diary_lock:
            self._attr_native_value=value
            self.async_write_ha_state()

    async def reset_amount(self):
        self._attr_native_value=0
        self.async_write_ha_state()
