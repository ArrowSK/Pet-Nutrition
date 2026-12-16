"""Synthetic local HA sensors, no network or physical devices."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import pytest
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry


@pytest.mark.asyncio
async def test_auto_discovery_meals_and_diary(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    from custom_components.pet_nutrition.sources import discover
    from homeassistant.helpers.template import Template
    from homeassistant.components.lovelace.const import LOVELACE_DATA
    from types import SimpleNamespace

    boards = {}
    hass.data[LOVELACE_DATA] = SimpleNamespace(dashboards=boards)
    source = MockConfigEntry(domain="synthetic", title="Test")
    source.add_to_hass(hass)

    def sensor(name, device, state, attrs):
        dev = dr.async_get(hass).async_get_or_create(
            config_entry_id=source.entry_id,
            identifiers={("synthetic", device)},
            name=device,
        )
        row = er.async_get(hass).async_get_or_create(
            "sensor",
            "synthetic",
            name,
            suggested_object_id=name,
            device_id=dev.id,
            config_entry=source,
        )
        hass.states.async_set(row.entity_id, state, attrs)
        return row.entity_id

    bowl = sensor("tray", "Feeder", "19", {"unit_of_measurement": "g"})
    weight = sensor("pet_weight", "Luna", "5.7", {"unit_of_measurement": "kg"})
    now = datetime.now(timezone.utc)
    stamp = int(now.timestamp() * 1000)
    logs = [
        dict(
            id=str(i + 1),
            type="EAT",
            event="Luna ate",
            firstSection=f"{sec}s",
            secondSection=f"{g}g",
            createTime=stamp,
        )
        for i, (g, sec) in enumerate(((8, 70), (3, 44), (8, 151)))
    ]
    logs.append(dict(logs[-1], id="999", type="FOOD_OUT"))
    events = sensor("feeder_last_log", "Feeder", "test", {"logs": logs, **logs[2]})
    entry = MockConfigEntry(
        domain="pet_nutrition",
        title="Luna",
        version=2,
        data=dict(
            name="Luna",
            bowl_entity=bowl,
            initial_weight=5.8,
            target_weight=4.9,
            dry_energy_density=304,
        ),
        options={"operating_mode": "observation"},
    )
    entry.add_to_hass(hass)
    assert discover(hass, entry) == (events, weight)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data
    await runtime.reports.task
    summary = runtime.reports.summary(runtime)
    assert summary["reported_g"] == 19 and summary["events"] == 3
    assert summary["reported_dry_kcal"] == 57.76 and summary["profile_kg"] == 5.7
    assert runtime.weight.latest() is None and runtime.control is None
    assert not runtime.nutrition.meals
    today = now.astimezone(ZoneInfo(hass.config.time_zone)).date().isoformat()
    assert "19.0,3,265" in await runtime.export_daily(today, today)
    await hass.async_block_till_done()
    layout = await boards["pet-nutrition-luna"].async_load(False)
    cards = layout["views"][0]["sections"][0]["cards"]
    template = next(
        c["content"] for c in cards if "Last feeder meal" in c.get("content", "")
    )
    assert "Last feeder meal" in Template(template, hass).async_render()

    async def press():
        await hass.services.async_call(
            "button", "press", {"entity_id": "button.luna_log_wet_food"}, blocking=True
        )

    for field, value in (("density", 80), ("grams", 50)):
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": "number.luna_wet_food_" + field, "value": value},
            blocking=True,
        )
    templates = [
        c["content"]
        for view in layout["views"]
        for section in view["sections"]
        for c in section["cards"]
        if c.get("content")
    ]
    rendered = [str(Template(t, hass).async_render()) for t in templates]
    assert any("40.0 kcal" in value and "Wet food" in value for value in rendered)
    assert any("58 kcal" in value for value in rendered)
    assert not runtime.nutrition.meals
    await press()
    assert runtime.reports.summary(runtime)["combined_estimate_kcal"] == 97.76
    assert runtime.daily(today)["logged_kcal_subtotal"] == 40
    with pytest.raises(HomeAssistantError):
        await press()
    assert len(runtime.nutrition.meals) == 1
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data
    await runtime.reports.task
    assert runtime.reports.summary(runtime)["events"] == 3
    assert runtime.diary["wet_grams"].native_value == 0
    assert await hass.config_entries.async_unload(entry.entry_id)
