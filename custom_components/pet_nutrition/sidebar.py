"""Entry-owned Lovelace panels with editable, registry-backed defaults."""

import logging
from copy import deepcopy

from homeassistant.components import frontend
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.start import async_at_started
from homeassistant.util import slugify

from .dashboard import build_dashboard, resolve_entities

_LOGGER = logging.getLogger(__name__)


def report_links(layout, route, sensor):
    """Supplement matching diary sections in memory without saving owner edits."""
    if not route:
        return layout
    result = deepcopy(layout)
    for view in result.get("views", []):
        if not isinstance(view, dict) or not isinstance(view.get("sections"), list):
            continue
        path = view.get("path")
        if path not in ("nutrition", "logging"):
            continue
        for section in view.get("sections", []):
            if not isinstance(section, dict):
                continue
            cards = section.get("cards", [])
            if not isinstance(cards, list) or not all(
                isinstance(c, dict) for c in cards
            ):
                continue
            if any(
                isinstance(c.get("tap_action"), dict)
                and c["tap_action"].get("navigation_path")
                in ("/" + route, "/" + route + "#foods")
                for c in cards
            ):
                continue
            if not any(
                c.get("heading") in ("Feeder today", "Wet food and treats")
                for c in cards
            ):
                continue
            action = {
                "action": "navigate",
                "navigation_path": "/"
                + route
                + ("#foods" if path == "logging" else ""),
            }
            cards.insert(
                1,
                {
                    "type": "tile",
                    "entity": sensor,
                    "hide_state": True,
                    "name": "Reports and foods · Admin"
                    if path == "nutrition"
                    else "Saved foods · Admin",
                    "icon": "mdi:file-chart-outline"
                    if path == "nutrition"
                    else "mdi:food-apple-outline",
                    "color": "teal",
                    "tap_action": action,
                    "icon_tap_action": action.copy(),
                    "grid_options": {"columns": 12, "rows": 1},
                },
            )
            break
    return result


class PetDashboard(LovelaceStorage):
    """Use HA's own card editor and storage. Never save defaults over user edits."""

    def __init__(self, hass, metadata, generated, report_route=None, sensor=None):
        super().__init__(hass, metadata)
        self.generated = generated
        self.report_route = report_route
        self.sensor = sensor

    async def _load(self):
        data = await super()._load()
        if data["config"] is None:
            data["config"] = self.generated
        data["config"] = report_links(data["config"], self.report_route, self.sensor)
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
                for key in ("tap_action", "icon_tap_action"):
                    action = card.get(key, {})
                    if action.get("action") == "navigate":
                        action["navigation_path"] = (
                            f"/{path}/{action['navigation_path']}"
                        )
    return config


@callback
def attach_dashboard(hass, entry):
    """Register after frontend startup and platform setup, including upgrades."""

    async def register(hass):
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
            layout = _layout(hass, entry, path, title)
            route = None
            if hass.data.get("pet_nutrition_report_ready"):
                try:
                    from . import report_panel

                    route = await report_panel.register(hass, entry, path)
                except Exception:
                    _LOGGER.exception("Could not register the report panel")
            sensor = er.async_get(hass).async_get_entity_id(
                "sensor", "pet_nutrition", f"{entry.entry_id}_bowl_entity"
            )
            dashboard = PetDashboard(
                hass, metadata, layout, route if sensor else None, sensor
            )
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
