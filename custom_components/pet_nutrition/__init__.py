"""Pet Nutrition observation integration."""
from homeassistant.const import Platform
from .configuration import migrate_options

PLATFORMS = [Platform.SENSOR, Platform.NUMBER]

async def async_setup_entry(hass, entry):
    """Set up read-only monitoring and manually editable observations."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass, entry):
    """Unload all entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

async def async_migrate_entry(hass, entry):
    """Upgrade without changing entry data, identity or entity unique IDs."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        hass.config_entries.async_update_entry(
            entry, version=2, options=migrate_options(entry.options)
        )
    return True
