"""Write a meal to the local diary only. No feeder bindings."""

from datetime import datetime, timezone
from uuid import uuid4
from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([LogMeal(entry, kind) for kind in ("wet", "treat")])


class LogMeal(ButtonEntity):
    _attr_icon = "mdi:book-plus-outline"

    def __init__(self, entry, kind):
        self.entry, self.kind = entry, kind
        self._attr_unique_id = f"{entry.entry_id}_log_{kind}"
        self._attr_name = f"{entry.title} Log {kind} food"

    async def async_press(self):
        runtime = self.entry.runtime_data
        async with runtime.diary_lock:
            grams = runtime.diary.get(self.kind + "_grams")
            density = runtime.diary.get(self.kind + "_density")
            if (
                not grams
                or not density
                or not grams.native_value
                or not density.native_value
            ):
                raise HomeAssistantError(
                    "Enter grams eaten and the label kcal per 100 g before saving."
                )
            await runtime.update_nutrition(
                "quick_meal",
                dict(
                    kind=self.kind,
                    amount=grams.native_value,
                    density=density.native_value,
                    meal_id=str(uuid4()),
                    timestamp=datetime.now(timezone.utc).isoformat(),
                ),
            )
            await grams.reset_amount()
