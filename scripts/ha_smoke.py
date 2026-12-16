"""Run against installed HA Core using a disposable configuration and fake states."""

import asyncio
from pathlib import Path
import shutil
import tempfile
from types import MappingProxyType
from importlib.metadata import version
from homeassistant import bootstrap, config_entries, core, loader


async def run(root):
    hass = core.HomeAssistant(root)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    try:
        assert await bootstrap.async_from_config_dict(
            {"homeassistant": {"time_zone": "Europe/Budapest"}, "lovelace": {}}, hass
        )
        await hass.async_start()
        hass.states.async_set("sensor.test_bowl", "50", {"unit_of_measurement": "g"})
        entry = config_entries.ConfigEntry(
            domain="pet_nutrition",
            title="Synthetic",
            version=1,
            minor_version=1,
            source="user",
            unique_id="sensor.test_bowl",
            discovery_keys=MappingProxyType({}),
            data={
                "name": "Synthetic",
                "bowl_entity": "sensor.test_bowl",
                "initial_weight": 5.7,
                "target_weight": 4.9,
                "dry_energy_density": 350,
            },
            options={},
            subentries_data=[],
        )
        await hass.config_entries.async_add(entry)
        await hass.async_block_till_done()
        assert entry.state == config_entries.ConfigEntryState.LOADED, entry.state
        assert entry.version == 2 and entry.runtime_data.control is None
        assert hass.services.has_service("pet_nutrition", "log_food")
        from homeassistant.helpers import entity_registry as er
        from custom_components.pet_nutrition.dashboard import (
            resolve_entities,
            build_dashboard,
        )

        rows = [
            dict(
                config_entry_id=r.config_entry_id,
                platform=r.platform,
                unique_id=r.unique_id,
                entity_id=r.entity_id,
                disabled_by=r.disabled_by,
            )
            for r in er.async_get(hass).entities.values()
        ]
        entities = resolve_entities(rows, entry.entry_id)
        assert (
            "nutrition_dry_equivalent_g" in entities and "local_accounting" in entities
        )
        assert len(build_dashboard(entities)["views"]) == 6
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        from homeassistant.components import frontend

        path = "pet-nutrition-synthetic"
        dashboards = hass.data[LOVELACE_DATA].dashboards
        assert frontend.async_panel_exists(hass, path)
        panel = dashboards[path]
        config = await panel.async_load(False)
        assert len(config["views"]) == 6 and await panel.async_json(False)
        assert panel.config["show_in_sidebar"]
        assert frontend.async_panel_exists(hass,path+"-reports")
        assert "Reports and foods" in str(config)
        await panel.async_save({**config, "title": "Owner edit"})
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        assert flow["type"] == "menu", flow
        form = await hass.config_entries.options.async_configure(
            flow["flow_id"], {"next_step_id": "observation"}
        )
        assert form["type"] == "form", form
        hass.config_entries.options.async_abort(form["flow_id"])
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert dashboards[path] is not panel
        assert (await dashboards[path].async_load(False))["title"] == "Owner edit"
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert not frontend.async_panel_exists(hass,path+"-reports")
        assert path not in dashboards and not frontend.async_panel_exists(hass, path)
        print("HA", version("homeassistant"), "lifecycle passed")
    finally:
        await hass.async_stop(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "custom_components",
            Path(directory) / "custom_components",
        )
        asyncio.run(run(directory))
