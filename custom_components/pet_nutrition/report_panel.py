"""Authenticated, on-demand report panel. Serve only static code over HTTP."""

from pathlib import Path
from base64 import b64encode
import voluptuous as vol
from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.panel_custom import async_register_panel
from homeassistant.core import callback
from .const import DOMAIN
from .vet_report import build_report

URL = "/pet_nutrition_static/report-041.js"


@websocket_api.websocket_command(
    {
        vol.Required("type"): "pet_nutrition/report",
        vol.Required("entry_id"): str,
        vol.Required("start"): str,
        vol.Required("end"): str,
        vol.Optional("pdf"): vol.In(["summary", "details"]),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def report(hass, connection, msg):
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    runtime = getattr(entry, "runtime_data", None)
    if entry is None or entry.domain != DOMAIN or runtime is None or not runtime.active:
        connection.send_error(msg["id"], "not_loaded", "This profile is unavailable.")
        return
    if runtime.reports.task and not runtime.reports.task.done():
        connection.send_error(
            msg["id"], "loading", "Meal history is loading. Try again shortly."
        )
        return
    try:
        # Logs, weights and report days are replaced on save, never edited in place.
        data = await hass.async_add_executor_job(
            build_report,
            runtime.nutrition,
            runtime.weight,
            runtime.reports.days,
            runtime.energy_density,
            hass.config.time_zone,
            msg["start"],
            msg["end"],
            runtime.history.evidence(runtime.ledger),
        )
    except (ValueError, OverflowError):
        connection.send_error(
            msg["id"], "invalid_range", "Choose a valid range of 1 to 400 days."
        )
        return
    data["status"] = runtime.reports.summary(runtime)["history_status"]
    data["pet"] = entry.title
    if "pdf" in msg:

        def generate():
            from .report_pdf import make_pdf

            return b64encode(make_pdf(data, msg["pdf"] == "details")).decode("ascii")

        payload = await hass.async_add_executor_job(generate)
        connection.send_result(msg["id"], {"pdf": payload})
    else:
        connection.send_result(msg["id"], data)


async def prepare(hass):
    if not hass.http or "frontend" not in hass.config.components:
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL, str(Path(__file__).with_name("report.js")), False)]
    )
    websocket_api.async_register_command(hass, report)
    hass.data["pet_nutrition_report_ready"] = True


async def register(hass, entry, path):
    route = path + "-reports"
    if route in hass.data.get(frontend.DATA_PANELS, {}):
        return None
    await async_register_panel(
        hass,
        route,
        "pet-nutrition-report",
        module_url=URL,
        require_admin=True,
        config={"entry_id": entry.entry_id, "dashboard": path},
    )
    panel = hass.data[frontend.DATA_PANELS][route]

    @callback
    def detach():
        if hass.data[frontend.DATA_PANELS].get(route) is panel:
            frontend.async_remove_panel(hass, route, warn_if_unknown=False)

    entry.async_on_unload(detach)
    return route
