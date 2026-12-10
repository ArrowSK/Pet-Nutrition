"""Ephemeral HA lifecycle, synthetic callbacks only."""
from unittest.mock import AsyncMock
import pytest


@pytest.mark.asyncio
async def test_control_runtime_disarmed_and_exclusive(isolated_pet_nutrition):
    hass = isolated_pet_nutrition
    from custom_components.pet_nutrition.control_runtime import ControlRuntime, OWNERS
    send, read, dispense = AsyncMock(return_value=True), AsyncMock(), AsyncMock()
    def make(entry):
        return ControlRuntime(hass, entry, "synthetic-feeder",
            interval_seconds=300, guard_seconds=120, read_evidence=read,
            dispense=dispense, channels={"local": send}, reminder_seconds=600)
    first, second = make("one"), make("two")
    await first.start()
    try:
        assert not await first.arm()
        with pytest.raises(RuntimeError):
            await second.start()
        from datetime import datetime, timezone
        await first.periodic(datetime.now(timezone.utc))
        dispense.assert_not_awaited()
        read.assert_not_awaited()
    finally:
        await first.stop()
    assert first.unsubscribe is None
    assert "synthetic-feeder" not in hass.data[OWNERS]
    await second.start()
    try:
        assert not second.scheduler.armed
    finally:
        await second.stop()
