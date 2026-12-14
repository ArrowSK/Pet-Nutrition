"""The only physical transport is replaced by a synthetic service in these tests."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.exceptions import HomeAssistantError


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario",
    [
        "valid",
        "stale",
        "expired",
        "budget",
        "observation",
        "advisory",
        "drift",
        "lost",
        "cancel",
    ],
)
async def test_supervised(isolated_pet_nutrition, scenario):
    hass = isolated_pet_nutrition
    from custom_components.pet_nutrition.control_config import build_control_draft

    now = datetime.now(timezone.utc)
    tz = hass.config.time_zone
    local = now.astimezone(ZoneInfo(tz))
    calls = []

    async def press(call):
        calls.append(call.data["entity_id"])

    # Load the native button platform before replacing its transport with the test double.
    from homeassistant.setup import async_setup_component
    assert await async_setup_component(hass,"button",{})
    hass.services.async_register("button", "press", press)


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
    )
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("pet_nutrition", "test-only")}
    )
    button = er.async_get(hass).async_get_or_create(
        "button", "synthetic", "one", suggested_object_id="fixed", device_id=device.id
    )
    hass.states.async_set(button.entity_id, now.isoformat())
    hass.states.async_set("sensor.bowl", "5", {"unit_of_measurement": "g"})
    meal = (local + timedelta(hours=5)).strftime("%H:%M")
    data = dict(
        device_id=device.id,
        action_kind="fixed_button",
        button_entity=button.entity_id,
        fixed_portions=1,
        action_reviewed=True,
        timezone=tz,
        daily_meals=meal + " 2",
        fallback_adequate=True,
        native_limit=40,
        offline_test_confirmed=True,
        offline_test_at=(now - timedelta(days=1)).isoformat(),
        offline_test_reference="test",
        approval_expires_at=(
            now + timedelta(days=-1 if scenario == "expired" else 1)
        ).isoformat(),
        daily_ceiling_portions=4,
        max_extra_per_command=1,
        portion_upper_g=10,
        approved_daily_dry_g=40,
        refill_below_g=15,
        bowl_ceiling_g=30,
        max_evidence_age_seconds=120,
    )
    if scenario == "expired":
        data["offline_test_at"] = (now - timedelta(days=3)).isoformat()
    draft = build_control_draft(
        data,
        now=(now - timedelta(days=2) if scenario == "expired" else now).isoformat(),
        action_exists=hass.services.has_service,
        target_matches=lambda b: True,
    )
    draft["button_registry_id"] = button.id
    mode = scenario if scenario in ("observation", "advisory") else "supervised"
    hass.config_entries.async_update_entry(
        entry,
        options={
            "control_draft": draft,
            "operating_mode": mode,
            "coverage_entity": "sensor.coverage",
            "notifications": True,
        },
    )
    report = dict(
        plan_id=draft["plan"]["plan_id"],
        device_id=device.id,
        day=local.date().isoformat(),
        timestamp=now.isoformat(),
        schedule=dict(draft["fallback"]["native_schedule"]),
        continuous=True,
        all_additions_covered=True,
        non_dry_logs_complete=True,
        healthy=True,
        supervision_completed=True,
        external_extra_grams_upper=0,
        external_extra_portions_upper=0,
    )
    if scenario == "stale":
        report["timestamp"] = (now - timedelta(minutes=10)).isoformat()
    if scenario == "drift":
        report["schedule"]["scheduled_limit"] = 50
    hass.states.async_set("sensor.coverage", "verified", report)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    observation = entry.runtime_data
    runtime = observation.control
    assert runtime is not None
    for i in [0, 2, 4]:
        await observation.update_weight(
            "record",
            dict(
                observation_id=str(i),
                kg=5.7,
                timestamp=(now - timedelta(days=i)).isoformat(),
            ),
        )
    await observation.update_weight("set_loss_limit", {"pct_week": 1})
    await observation.update_nutrition("set_budget", dict(day=report["day"], kcal=180))
    if scenario == "budget":
        await observation.update_nutrition(
            "add_profile",
            dict(profile_id="wet", name="Wet", food_type="wet", kcal_per_100g=100),
        )
        await observation.update_nutrition(
            "log_meal",
            dict(meal_id="m", profile_id="wet", grams=120, timestamp=now.isoformat()),
        )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "pet_nutrition",
            "arm_control",
            {"entry_id": entry.entry_id, "confirm_one_attempt": True},
            blocking=True,
        )
    assert not calls and not runtime.scheduler.armed
    assert await runtime.arm() == (scenario in ("valid", "lost", "cancel")), (
        observation.control_status
    )
    if scenario == "lost":
        hass.states.async_set("sensor.coverage", "unavailable")
    if scenario == "cancel":
        await runtime.disarm()
    await runtime.periodic(now)
    await runtime.periodic(now + timedelta(minutes=5))
    assert not runtime.scheduler.armed
    assert calls == ([button.entity_id] if scenario == "valid" else [])
    if scenario == "valid":
        assert not await runtime.arm()
        assert len(observation.control_status["pending_requests"]) == 1
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert not await entry.runtime_data.control.arm()
    assert await hass.config_entries.async_unload(entry.entry_id)
