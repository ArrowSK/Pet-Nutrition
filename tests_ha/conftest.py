"""Isolated Home Assistant fixtures; never connect to external installations."""
from pathlib import Path
import shutil
import pytest

pytest_plugins = ("pytest_homeassistant_custom_component",)

@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    yield

@pytest.fixture
async def isolated_pet_nutrition(hass):
    """Copy the exact checkout into the ephemeral HA config directory."""
    source = Path(__file__).resolve().parents[1] / "custom_components" / "pet_nutrition"
    destination = Path(hass.config.path("custom_components", "pet_nutrition"))
    if not (source / "manifest.json").is_file():
        raise RuntimeError("Integration checkout missing")
    await hass.async_add_executor_job(lambda: shutil.copytree(
        source, destination, dirs_exist_ok=True))
    from homeassistant import loader
    # Refresh the discovery cache after placing the integration in the test config.
    hass.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
    integration = await loader.async_get_integration(hass, "pet_nutrition")
    assert integration.domain == "pet_nutrition"
    return hass
