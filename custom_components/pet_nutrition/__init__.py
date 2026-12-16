"""Pet Nutrition observation integration."""
from homeassistant.const import Platform
from .sidebar import attach_dashboard
from .configuration import migrate_options
from .observation_store import ObservationStore
from .nutrition_services import register_services
from .control_entry import start_control, stop_control
from .control_services import register_control_services

PLATFORMS = [Platform.SENSOR, Platform.NUMBER, Platform.BUTTON]

async def async_setup(hass, config):
    """Offer the optional admin report when the HA frontend is installed."""
    if "frontend" in hass.config.components:
        try:
            from .report_panel import prepare
            await prepare(hass)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Report panel unavailable. Monitoring remains active")
    return True


async def async_setup_entry(hass, entry):
    """Set up read-only monitoring and manually editable observations."""
    runtime = ObservationStore(hass, entry)
    try:
        await runtime.start()
        entry.runtime_data = runtime
        await start_control(hass, entry, runtime)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        runtime.reports.start()
        attach_dashboard(hass, entry)
        register_services(hass)
        register_control_services(hass)
        entry.async_on_unload(entry.add_update_listener(_reload_options))
    except Exception:
        await stop_control(runtime)
        await runtime.stop()
        raise
    return True

async def async_unload_entry(hass, entry):
    """Unload all entities."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await stop_control(entry.runtime_data)
    await entry.runtime_data.stop()
    return True

async def _reload_options(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_migrate_entry(hass, entry):
    """Upgrade without changing entry data, identity or entity unique IDs."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        hass.config_entries.async_update_entry(
            entry, version=2, options=migrate_options(entry.options)
        )
    return True
