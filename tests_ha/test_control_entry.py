"""Isolated configuration-to-runtime regression, no physical calls."""
from datetime import datetime, timedelta, timezone
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

@pytest.mark.asyncio
async def test_saved_draft_loads_disarmed(isolated_pet_nutrition):
    hass=isolated_pet_nutrition
    from custom_components.pet_nutrition.control_config import build_control_draft
    from homeassistant.helpers import device_registry as dr
    now=datetime.now(timezone.utc)
    entry=MockConfigEntry(domain="pet_nutrition",title="Synthetic",version=2,
        data={"name":"Synthetic","bowl_entity":"sensor.synthetic_bowl",
              "initial_weight":5.7,"target_weight":4.9,"dry_energy_density":350})
    entry.add_to_hass(hass)
    device=dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id,
        identifiers={("pet_nutrition","synthetic-feeder")})
    data=dict(device_id=device.id,action_kind="quantity_action",
        quantity_action="synthetic.dispense",portions_field="portions",action_reviewed=True,
        timezone=hass.config.time_zone,daily_meals="08:00 2\n18:00 1",
        fallback_adequate=True,offline_test_confirmed=True,
        offline_test_at=(now-timedelta(days=1)).isoformat(),offline_test_reference="synthetic",
        approval_expires_at=(now+timedelta(days=1)).isoformat(),
        daily_ceiling_portions=5,max_extra_per_command=1,portion_upper_g=10,
        approved_daily_dry_g=50,refill_below_g=15,bowl_ceiling_g=30,max_evidence_age_seconds=60)
    draft=build_control_draft(data,now=now.isoformat(),
        action_exists=lambda *a:True,target_matches=lambda b:True)
    hass.config_entries.async_update_entry(entry,options={"control_draft":draft})
    hass.states.async_set("sensor.synthetic_bowl","10",{"unit_of_measurement":"g"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    observation=entry.runtime_data
    assert observation.active
    assert observation.control is not None
    assert not observation.control.scheduler.armed
    assert observation.control.scheduler.plan.baseline_portions==3
    assert not await observation.control.arm()
    await observation.control.disarm()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert observation.control is None
