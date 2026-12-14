"""Transactional archive and notification checks using temporary HA stores."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry


async def setup(hass, options=None):
    entry = MockConfigEntry(
        domain="pet_nutrition",
        title="Synthetic",
        version=2,
        data={
            "name": "Synthetic",
            "bowl_entity": "sensor.bowl",
            "initial_weight": 5.7,
            "target_weight": 4.9,
            "dry_energy_density": 350,
        },
        options=options or {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.asyncio
async def test_seal_reload_and_reject_corruption(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    entry = await setup(hass)
    runtime = entry.runtime_data
    start = datetime(2023, 1, 1, 12, tzinfo=timezone.utc)
    for i in range(600):
        stamp = (start + timedelta(days=i)).isoformat()
        runtime.reconciler.observe("bowl", "sensor.bowl", 20, stamp)
        runtime.local_accounting.observe("bowl", 20, stamp)
    runtime.dirty = True
    await runtime.flush()
    assert "2023-01" in runtime.archives
    before = await runtime.export_daily("2023-01-01", "2023-12-31")
    assert len(before.splitlines()) == 366
    assert await hass.config_entries.async_reload(entry.entry_id)
    runtime = entry.runtime_data
    assert await runtime.export_daily("2023-01-01", "2023-12-31") == before
    assert runtime.local_accounting.summary("2023-01-02")["samples"] == 1
    assert await hass.config_entries.async_unload(entry.entry_id)
    await runtime.archive_store("2023-01").async_save({"damaged": True})
    with pytest.raises(ValueError, match="damaged"):
        await type(runtime)(hass, entry).start()


@pytest.mark.asyncio
async def test_failed_flush_stops_recording(isolated_pet_nutrition, monkeypatch):
    hass = isolated_pet_nutrition
    entry = await setup(hass)
    rt = entry.runtime_data
    rt.dirty = True
    monkeypatch.setattr(rt.store, "async_save", AsyncMock(side_effect=OSError("test")))
    with pytest.raises(OSError):
        await rt.flush()
    assert rt.failed
    assert "storage" in rt.alert_status(datetime.now(timezone.utc))["alerts"]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_delivery_dedup_and_restart(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    sent = []

    async def send(call):
        sent.append(dict(call.data))

    hass.services.async_register("notify", "send_message", send)
    hass.states.async_set("notify.synthetic", "unknown")
    entry = await setup(
        hass, {"notifications": True, "notify_entity": "notify.synthetic"}
    )
    now = datetime.now(timezone.utc)
    await entry.runtime_data.periodic_alerts(now)
    assert len(sent) == 1 and sent[0]["entity_id"] == "notify.synthetic"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await entry.runtime_data.periodic_alerts(now + timedelta(minutes=1))
    assert len(sent) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_silent_store_failure_detected(isolated_pet_nutrition, monkeypatch):
    from custom_components.pet_nutrition.persistence import Store
    from homeassistant.helpers.storage import Store as HAStore

    store = Store(isolated_pet_nutrition, 1, "pet_nutrition_test")
    await store.async_save({"revision": 1})
    monkeypatch.setattr(HAStore, "async_save", AsyncMock(return_value=None))
    with pytest.raises(OSError, match="readback"):
        await store.async_save({"revision": 2})
