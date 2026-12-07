"""Pet Nutrition observation integration."""
from homeassistant.const import Platform

PLATFORMS = [Platform.SENSOR, Platform.NUMBER]

async def async_setup_entry(hass, entry):
    """Set up read-only monitoring and manually editable observations."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass, entry):
    """Unload all entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
