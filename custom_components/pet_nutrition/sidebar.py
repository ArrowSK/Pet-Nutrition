"""Entry-owned Lovelace panels with editable, registry-backed defaults."""

import logging

from homeassistant.components import frontend
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.start import async_at_started
from homeassistant.util import slugify

from .dashboard import build_dashboard, resolve_entities

_LOGGER = logging.getLogger(__name__)


class PetDashboard(LovelaceStorage):
    """Use HA's own card editor and storage. Never save defaults over user edits."""

    def __init__(self, hass, metadata, generated):
        super().__init__(hass, metadata)
        self.generated = generated

    async def _load(self):
        data = await super()._load()
        if data["config"] is None:
            data["config"] = self.generated
        return data


def _layout(hass, entry, path, title):
    rows = (
        {
            "config_entry_id": row.config_entry_id,
            "platform": row.platform,
            "unique_id": row.unique_id,
            "entity_id": row.entity_id,
            "disabled_by": row.disabled_by,
        }
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    )
    config = build_dashboard(resolve_entities(rows, entry.entry_id), title=title)
    # Bare relative URLs resolve differently at /dashboard and /dashboard/view.
    for view in config["views"]:
        for section in view["sections"]:
            for card in section["cards"]:
                action = card.get("tap_action", {})
                if action.get("action") == "navigate":
                    action["navigation_path"] = f"/{path}/{action['navigation_path']}"
    return config


@callback
def attach_dashboard(hass, entry):
    """Register after frontend startup and platform setup, including upgrades."""

    @callback
    def register(hass):
        data = hass.data.get(LOVELACE_DATA)
        if data is None or hass.config.recovery_mode:
            return
        try:
            title = f"Pet Nutrition · {entry.title}"
            base = "pet-nutrition-" + (slugify(entry.title, separator="-") or "pet")
            path = base
            if path in data.dashboards or path in hass.data.get(
                frontend.DATA_PANELS, {}
            ):
                path = f"{base}-{entry.entry_id.lower()}"
            if path in data.dashboards or path in hass.data.get(
                frontend.DATA_PANELS, {}
            ):
                _LOGGER.warning("Dashboard path %s is already in use", path)
                return
            metadata = {
                "id": f"pet_nutrition_{entry.entry_id}",
                "url_path": path,
                "mode": "storage",
                "title": title,
                "icon": "mdi:paw",
                "show_in_sidebar": True,
                "require_admin": False,
            }
            dashboard = PetDashboard(hass, metadata, _layout(hass, entry, path, title))
            data.dashboards[path] = dashboard
            try:
                frontend.async_register_built_in_panel(
                    hass,
                    "lovelace",
                    sidebar_title=title,
                    sidebar_icon=metadata["icon"],
                    frontend_url_path=path,
                    config={"mode": dashboard.mode},
                    require_admin=False,
                )
            except Exception:
                data.dashboards.pop(path, None)
                raise

            panel = hass.data[frontend.DATA_PANELS][path]

            @callback
            def detach():
                if data.dashboards.get(path) is dashboard:
                    data.dashboards.pop(path)
                    if hass.data.get(frontend.DATA_PANELS, {}).get(path) is panel:
                        frontend.async_remove_panel(hass, path, warn_if_unknown=False)

            entry.async_on_unload(detach)
        except Exception:
            _LOGGER.exception(
                "Dashboard unavailable for %s. Monitoring remains active", entry.title
            )

    entry.async_on_unload(async_at_started(hass, register))
