"""Verify automatic dashboard registration without a running browser."""

from types import SimpleNamespace
import pytest
from homeassistant.components import frontend
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry


async def add_pet(hass, name, source):
    entry = MockConfigEntry(
        domain="pet_nutrition",
        title=name,
        version=2,
        data={
            "name": name,
            "bowl_entity": source,
            "initial_weight": 5.7,
            "target_weight": 4.9,
            "dry_energy_density": 304,
        },
        options={"operating_mode": "observation"},
    )
    entry.add_to_hass(hass)
    hass.states.async_set(source, "19", {"unit_of_measurement": "g"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.asyncio
async def test_profile_dashboard(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    boards = {}
    hass.data[LOVELACE_DATA] = SimpleNamespace(dashboards=boards)
    entry = await add_pet(hass, "Fiona", "sensor.bowl")
    path = "pet-nutrition-fiona"
    assert path in hass.data[frontend.DATA_PANELS]
    assert boards[path].config["title"] == "Pet Nutrition · Fiona"
    data = await boards[path].async_load(False)
    views = data["views"]
    assert [v["path"] for v in views if not v.get("subview")] == [
        "overview",
        "nutrition",
        "weight",
        "health",
        "settings",
    ]
    paths = {f"/{path}/{v['path']}" for v in views}
    links = [
        c["tap_action"]["navigation_path"]
        for v in views
        for s in v["sections"]
        for c in s["cards"]
        if c.get("tap_action", {}).get("action") == "navigate"
    ]
    assert links and set(links) <= paths and f"/{path}/logging" in links
    assert "sensor.fiona_bowl_mass" in str(data)
    assert entry.runtime_data.control is None
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not boards and path not in hass.data[frontend.DATA_PANELS]
    er.async_get(hass).async_update_entity(
        "sensor.fiona_bowl_mass", new_entity_id="sensor.renamed_bowl"
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    updated = await boards[path].async_load(False)
    assert "sensor.renamed_bowl" in str(updated)
    await boards[path].async_save({**updated, "title": "Custom", "views": views[:1]})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    saved = await boards[path].async_load(False)
    assert saved["title"] == "Custom" and len(saved["views"]) == 1
    assert len(boards) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_duplicate_names_and_existing_dashboard(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    path = "pet-nutrition-fiona"
    existing = object()
    boards = {path: existing}
    hass.data[LOVELACE_DATA] = SimpleNamespace(dashboards=boards)
    first = await add_pet(hass, "Fiona", "sensor.bowl_1")
    second = await add_pet(hass, "Fiona", "sensor.bowl_2")
    assert boards[path] is existing and len(boards) == 3
    for entry in (first, second):
        own = boards[f"{path}-{entry.entry_id.lower()}"]
        assert own.config["id"] == "pet_nutrition_" + entry.entry_id
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert boards == {path: existing}
