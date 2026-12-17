"""Discover entry-local sensors and retain only sanitised meal observations."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from zoneinfo import ZoneInfo
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from .intake import parse_event, summarise
from .mass import grams
from .persistence import Store

_LOGGER = logging.getLogger(__name__)


def supports_meals(state):
    """Match the formats consumed by event_rows, including an empty log."""
    if state is None:
        return False
    attrs = state.attributes
    return (
        isinstance(attrs.get("meal_events"), (tuple, list))
        or (isinstance(attrs.get("logs"), (list, tuple)) and (
            not attrs["logs"] or any(isinstance(r, dict) and r.get("type") in ("EAT", "meal", "FOOD_OUT") for r in attrs["logs"])
        ))
        or (attrs.get("type") in ("EAT", "meal") and "id" in attrs)
        or (attrs.get("event_type") in ("meal", "food_consumed", "eating") and "pet" in attrs
            and ("grams" in attrs or ("mass" in attrs and "unit" in attrs)))
    )


def newer(candidate, previous):
    """CATLINK refreshes a single eating session while it is in progress."""
    return (
        datetime.fromisoformat(candidate["timestamp"]),
        candidate.get("seconds") or 0,
    ) > (datetime.fromisoformat(previous["timestamp"]), previous.get("seconds") or 0)


def collect(records, states, pet, now, zone):
    """Collapse overlapping log snapshots before merging with saved history."""
    for state in states:
        for row in event_rows(state):
            parsed = parse_event(row, pet, now)
            if not parsed:
                continue
            key, record = parsed
            stamp = datetime.fromisoformat(record["timestamp"])
            if now - stamp > timedelta(days=400):
                continue
            day = stamp.astimezone(zone).date().isoformat()
            # Generic sources can reuse their sequence numbers each day.
            identity = (None if row["type"] == "EAT" else day, key)
            if identity not in records or (
                identity[0] is None and newer(record, records[identity][1])
            ):
                records[identity] = (day, record)


def merge(days, records):
    """Copy changed days only. A revised session can cross local midnight."""
    locations = {}
    if any(day is None for day, _ in records):
        for day, entries in days.items():
            for key in entries:
                if (None, key) in records:
                    locations.setdefault(key, []).append(day)
    changed = {}
    for (scope, key), (day, record) in records.items():
        if scope is None:
            previous = locations.get(key, [])
            for old_day in previous:
                old = days[old_day][key]
                if not newer(record, old):
                    day, record = old_day, old
            for old_day in previous:
                if old_day != day:
                    if old_day not in changed:
                        changed[old_day] = dict(days[old_day])
                    changed[old_day].pop(key, None)
        elif key in days.get(day, {}):
            continue
        if days.get(day, {}).get(key) != record:
            if day not in changed:
                changed[day] = dict(days.get(day, {}))
            changed[day][key] = record
    return changed


def discover(hass, entry):
    registry = er.async_get(hass)
    bowl = registry.async_get(entry.data["bowl_entity"])
    events, weights = [], []
    if bowl and bowl.config_entry_id:
        for row in er.async_entries_for_config_entry(registry, bowl.config_entry_id):
            if (
                row.disabled_by
                or not row.entity_id.startswith(("sensor.", "event."))
                or not row.device_id
            ):
                continue
            state = hass.states.get(row.entity_id)
            attrs = state.attributes if state else {}
            if row.device_id == bowl.device_id and (
                row.entity_id.endswith("_last_log") or supports_meals(state)
            ):
                events.append(row.entity_id)
            device = dr.async_get(hass).async_get(row.device_id)
            if (
                device
                and (device.name_by_user or device.name or "").strip().casefold()
                == entry.title.strip().casefold()
            ):
                if (
                    row.entity_id.endswith("_weight")
                    and attrs.get("unit_of_measurement") == "kg"
                    and row.device_id != bowl.device_id
                ):
                    weights.append(row.entity_id)
    return (
        entry.options.get("meal_event_entity")
        or (events[0] if len(events) == 1 else None),
        entry.options.get("animal_weight_entity")
        or (weights[0] if len(weights) == 1 else None),
    )


def event_rows(state):
    if state is None or state.state in ("unavailable", "unknown"):
        return []
    attrs = state.attributes
    logs = attrs.get("meal_events") or attrs.get("logs") or []
    if getattr(state,"entity_id","").startswith("event.") and attrs.get("event_type") in ("meal", "food_consumed", "eating"):
        return [dict(attrs, type="meal", id=attrs.get("id", state.state),
                     timestamp=attrs.get("timestamp", state.state))]
    return [*logs, dict(attrs)] if isinstance(logs, (tuple, list)) else []


class Observations:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.store = Store(hass, 1, "pet_nutrition_events_" + entry.entry_id)
        self.zone = ZoneInfo(hass.config.time_zone)
        self.days = {}
        self.source = self.weight_source = None
        self.history_status = "waiting"
        self.lock = asyncio.Lock()
        self.closed = False
        self.unsubscribe = None
        self.task = None
        self.failed = False

    def start(self):
        @callback
        def ready(hass):
            self.task = self.entry.async_create_background_task(
                hass, self.load(), "Pet Nutrition reported meals"
            )

        self.entry.async_on_unload(async_at_started(self.hass, ready))

    def refresh(self):
        if not self.closed:
            async_dispatcher_send(
                self.hass, "pet_nutrition_meals_" + self.entry.entry_id
            )

    async def stop(self):
        self.closed = True
        if self.unsubscribe:
            self.unsubscribe()
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        async with self.lock:
            pass

    async def load(self):
        try:
            saved = await self.store.async_load()
            if saved:
                if saved["schema"] != 1 or saved["timezone"] != self.zone.key:
                    raise ValueError("Unsupported event history")
                self.days = saved["days"]
            await self.connect()
        except Exception:
            self.failed = True
            self.history_status = "read_error"
            _LOGGER.exception("Reported meal history unavailable")
        finally:
            self.refresh()

    async def connect(self):
        self.source, self.weight_source = discover(self.hass, self.entry)
        if not self.source:
            self.history_status = "consumption_counter" if self.entry.data.get("consumed_total_entity") else "select_source"
            return
        self.unsubscribe = async_track_state_change_event(
            self.hass, [self.source], self.changed
        )
        await self.ingest([self.hass.states.get(self.source)])
        if "recorder" not in self.hass.config.components:
            self.history_status = "live_only"
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.history import get_significant_states

            now = datetime.now(timezone.utc)
            pet = self.entry.title

            def read():
                states = get_significant_states(
                    self.hass,
                    now - timedelta(days=30),
                    now,
                    entity_ids=[self.source],
                    include_start_time_state=False,
                    significant_changes_only=False,
                )
                # Parse and deduplicate rolling log windows off the HA event loop.
                found = {}
                collect(found, states.get(self.source, []), pet, now, self.zone)
                return found

            snapshots = await get_instance(self.hass).async_add_executor_job(read)
            await self.ingest([], snapshots)
            self.history_status = "recorder_checked"
        except Exception:
            self.history_status = "live_only"
            _LOGGER.warning(
                "Meal history could not be read from Recorder", exc_info=True
            )

    async def changed(self, event):
        await self.ingest([event.data.get("new_state")])
        self.refresh()

    async def ingest(self, states, snapshots=()):
        async with self.lock:
            if self.closed or self.failed:
                return
            now = datetime.now(timezone.utc)
            records = dict(snapshots)
            collect(records, states, self.entry.title, now, self.zone)
            changes = merge(self.days, records)
            if not changes:
                return
            cutoff = (
                now.astimezone(self.zone).date() - timedelta(days=400)
            ).isoformat()
            candidate = {d: v for d, v in self.days.items() if d >= cutoff}
            for day, entries in changes.items():
                if entries:
                    candidate[day] = entries
                else:
                    candidate.pop(day, None)
            try:
                await self.store.async_save(
                    {"schema": 1, "timezone": self.zone.key, "days": candidate}
                )
            except Exception:
                self.failed = True
                _LOGGER.exception("Could not save reported meal events")
                return
            self.days = candidate

    def summary(self, runtime):
        today = datetime.now(self.zone).date().isoformat()
        result = summarise(
            list(self.days.get(today, {}).values()),
            runtime.energy_density,
            runtime.daily(today),
        )
        weight = (
            self.hass.states.get(self.weight_source) if self.weight_source else None
        )
        mass = (
            grams(weight.state, weight.attributes.get("unit_of_measurement"))
            if weight
            else None
        )
        status = self.history_status
        state = self.hass.states.get(self.source) if self.source else None
        if self.source and (state is None or state.state in ("unknown", "unavailable")):
            status = "source_unavailable"
        elif self.source and not supports_meals(state):
            status = "invalid_source"
        result.update(
            history_status="storage_error" if self.failed else status,
            event_source=self.entry.data.get("consumed_total_entity") if result["intake_source"] == "counter" else self.source,
            weight_source=self.weight_source,
            profile_kg=mass / 1000 if mass and 100 <= mass <= 200000 else None,
        )
        return result
