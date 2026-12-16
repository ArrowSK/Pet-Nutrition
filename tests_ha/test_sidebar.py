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
    for v in views:
        for section in v["sections"]:
            for card in section["cards"]:
                if card.get("tap_action", {}).get("action") == "navigate":
                    assert card["icon_tap_action"] == card["tap_action"]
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


@pytest.mark.asyncio
async def test_report_ws(isolated_pet_nutrition, hass_ws_client):
    from base64 import b64decode
    from homeassistant.setup import async_setup_component

    hass = isolated_pet_nutrition
    assert await async_setup_component(hass, "websocket_api", {})
    entry = await add_pet(hass, "Luna", "sensor.test_bowl")
    from homeassistant.components import websocket_api
    from custom_components.pet_nutrition.report_panel import report

    websocket_api.async_register_command(hass, report)
    await entry.runtime_data.reports.task
    ws = await hass_ws_client(hass)
    request = dict(
        type="pet_nutrition/report",
        entry_id=entry.entry_id,
        start="2026-01-01",
        end="2026-01-07",
    )
    await ws.send_json({"id": 1, **request})
    reply = await ws.receive_json()
    assert reply["success"], reply
    assert len(reply["result"]["rows"]) == 7
    await ws.send_json({"id": 2, **request, "pdf": "details"})
    reply = await ws.receive_json()
    assert reply["success"], reply
    assert b64decode(reply["result"]["pdf"]).startswith(b"%PDF-")
    await ws.send_json({"id": 3, **request, "end": "2028-01-01"})
    assert not (await ws.receive_json())["success"]
    assert await hass.config_entries.async_unload(entry.entry_id)
