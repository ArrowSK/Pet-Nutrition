"""Exercise integration setup, storage, service responses and unload in isolated HA."""
from datetime import datetime, timezone
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from homeassistant.const import STATE_UNAVAILABLE

DOMAIN = "pet_nutrition"


@pytest.mark.asyncio
async def test_observation_lifecycle(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    hass.states.async_set("sensor.synthetic_bowl", "50", {"unit_of_measurement": "g"})
    entry = MockConfigEntry(domain=DOMAIN, title="Synthetic pet", version=1,
                            data={"name": "Synthetic pet", "bowl_entity": "sensor.synthetic_bowl",
                                  "initial_weight": 5.7, "target_weight": 4.9,
                                  "dry_energy_density": 350})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.version == 2
    assert entry.options["operating_mode"] == "observation"
    runtime = entry.runtime_data
    assert runtime.active
    hass.states.async_set("sensor.synthetic_bowl", "40", {"unit_of_measurement": "g"})
    await hass.async_block_till_done()
    assert not any(e["kind"].startswith("consumed") for e in runtime.ledger.events)
    hass.states.async_set("sensor.synthetic_bowl", "30", {"unit_of_measurement": "g"})
    await hass.async_block_till_done()
    summary = runtime.local_accounting_summary(datetime.now(timezone.utc))
    assert summary["bowl_decrease_g"] == 10
    assert summary["accounting_complete"] is False
    await hass.services.async_call(DOMAIN, "add_food_profile", {
        "entry_id": entry.entry_id, "profile_id": "test", "name": "Synthetic",
        "food_type": "wet", "kcal_per_100g": 80}, blocking=True)
    await hass.services.async_call(DOMAIN, "log_food", {
        "entry_id": entry.entry_id, "meal_id": "test", "profile_id": "test",
        "grams": 50, "timestamp": datetime.now(timezone.utc).isoformat()}, blocking=True)
    assert runtime.nutrition.meals["test"]["grams"] == 50
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not runtime.active
    assert runtime.unsubscribe is None
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.nutrition.meals["test"]["grams"] == 50
    assert entry.runtime_data.local_accounting_summary(datetime.now(timezone.utc))["bowl_decrease_g"] == 10
    assert await hass.config_entries.async_unload(entry.entry_id)
