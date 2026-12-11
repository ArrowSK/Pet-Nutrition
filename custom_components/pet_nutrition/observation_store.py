"""Local HA persistence for the observation ledger; never calls an actuator."""
import asyncio
import logging
from datetime import datetime, timezone
from homeassistant.helpers.event import async_track_time_interval
from datetime import timedelta
from .reporting import csv_report
from .alerts import AlertJournal, assess, settings
from homeassistant.components import persistent_notification
from zoneinfo import ZoneInfo
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_state_change_event
from .configuration import SOURCE_KEYS
from .ledger import Ledger
from .local_accounting import LocalAccounting
from homeassistant.core import callback
import hashlib
import json
from .mass import grams
from .reconciliation import Reconciler
from .nutrition import Nutrition
from .weight import WeightHistory

_LOGGER = logging.getLogger(__name__)


class ObservationStore:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, 1, f"pet_nutrition_ledger_{entry.entry_id}")
        self.nutrition_store = Store(hass, 1, f"pet_nutrition_food_{entry.entry_id}")
        self.alert_store = Store(hass, 1, f"pet_nutrition_alerts_{entry.entry_id}")
        self.alert_unsubscribe = None
        self.weight_store = Store(hass, 1, f"pet_nutrition_weight_{entry.entry_id}")
        self.lock = asyncio.Lock()
        self.unsubscribe = None
        self.flush_unsubscribe = None
        self.dirty = False
        self.tasks = set()
        self.active = False
        self.failed = False
        self.local_accounting = None
        self.local_accounting_error = None
        self.sources = {entry.data[k]: role for k, role in
                        zip(SOURCE_KEYS, ("bowl", "consumed", "dispensed"))
                        if entry.data.get(k)}

    async def start(self):
        saved = await self.store.async_load()
        self.ledger = Ledger(saved)
        # Store derived accounting in the same snapshot as its source ledger.
        # The source binding and timezone are part of its identity; never mix series.
        identity = hashlib.sha256(json.dumps(self.sources, sort_keys=True).encode()).hexdigest()
        try:
            self.local_accounting = LocalAccounting(source_id=identity,
                timezone=self.hass.config.time_zone, max_gap_seconds=900, noise_g=2.0,
                snapshot=saved.get("local_accounting") if saved else None)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self.local_accounting_error = "stored_accounting_unavailable"
            _LOGGER.warning("Local accounting unavailable; preserving existing observation ledger")
        self._retained_accounting = saved.get("local_accounting") if saved else None
        self.nutrition = Nutrition(await self.nutrition_store.async_load())
        self.weight = WeightHistory(await self.weight_store.async_load())
        self.alert_journal = AlertJournal(await self.alert_store.async_load())
        self.reconciler = Reconciler(
            self.ledger, consumed_source=self.entry.data.get(SOURCE_KEYS[1]))
        self.active = True
        self.unsubscribe = async_track_state_change_event(
            self.hass, list(self.sources), self.changed)
        # Start each session without claiming quantities across downtime.
        self.ledger.baselines.clear()
        self.dirty = True
        for source in self.sources:
            state = self.hass.states.get(source)
            if state is not None:
                # Seed only a baseline, never a fresh observation or counter delta.
                role = self.sources[source]
                value = grams(state.state, state.attributes.get("unit_of_measurement"))
                if value is not None and (role == "bowl" or state.attributes.get("state_class") == "total_increasing"):
                    self.ledger.baselines[role] = {"source": source, "grams": value,
                                                   "timestamp": state.last_updated.isoformat()}
        # Do not infer counter changes across downtime: first post-start counter
        # event re-baselines even if the cached HA state was valid.
        for role in ("consumed", "dispensed"):
            self.ledger.baselines.pop(role, None)
        await self.flush()
        self.flush_unsubscribe = async_track_time_interval(
            self.hass, self.periodic_flush, timedelta(seconds=60))
        self.alert_unsubscribe = async_track_time_interval(
            self.hass, self.periodic_alerts, timedelta(minutes=5))

    def alert_status(self, now):
        tz = self.hass.config.time_zone
        today = now.astimezone(ZoneInfo(tz)).date().isoformat()
        return assess(options=self.entry.options, now=now.isoformat(),
                      bowl=self.ledger.baselines.get("bowl"),
                      daily=self.nutrition.daily(today, tz, self.ledger.events),
                      weight=self.weight.summary(now.isoformat(), tz),
                      storage_healthy=self.active and not self.failed)

    async def periodic_alerts(self, now):
        async with self.lock:
            if not self.active:
                return
            config = settings(self.entry.options)
            if not config["notifications"]:
                return
            status = self.alert_status(now)
            alerts = status["alerts"]
            due = self.alert_journal.due(alerts, now.isoformat(), config["cooldown_minutes"])
            if not due:
                return
            candidate = AlertJournal(self.alert_journal.snapshot())
            for key in due:
                # A stable ID replaces the existing local notification instead of
                # flooding the notification drawer. No external delivery.
                persistent_notification.async_create(
                    self.hass, alerts[key]["message"],
                    title=f"{self.entry.title}: nutrition monitoring",
                    notification_id=f"pet_nutrition_{self.entry.entry_id}_{key}")
                candidate.mark(key, now.isoformat())
            try:
                await self.alert_store.async_save(candidate.snapshot())
                self.alert_journal = candidate
            except Exception:
                # Avoid repeated delivery attempts in this session if persistence fails.
                self.alert_journal = candidate
                _LOGGER.exception("Pet Nutrition alert history could not be saved")

    async def periodic_flush(self, now):
        await self.flush()

    async def flush(self):
        async with self.lock:
            if not self.dirty or self.failed:
                return
            try:
                snapshot = self.ledger.snapshot()
                if self.local_accounting is not None:
                    snapshot["local_accounting"] = self.local_accounting.snapshot()
                elif self._retained_accounting is not None:
                    snapshot["local_accounting"] = self._retained_accounting
                await self.store.async_save(snapshot)
                self.dirty = False
            except Exception:
                self.failed = True
                _LOGGER.exception("Pet Nutrition ledger save failed; recording suspended")
                raise

    @callback
    def changed(self, event):
        if not self.active or self.failed:
            return
        source = event.data["entity_id"]
        state = event.data.get("new_state")
        task = self.hass.async_create_task(
            self.record(source, state, event.time_fired.isoformat()))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def record(self, source, state, timestamp):
        async with self.lock:
            if self.failed:
                return
            role = self.sources[source]
            value = None
            if state is not None:
                if role == "bowl" or state.attributes.get("state_class") == "total_increasing":
                    value = grams(state.state, state.attributes.get("unit_of_measurement"))
            if self.reconciler.observe(role, source, value, timestamp):
                self.dirty = True
                if self.local_accounting is not None:
                    self.local_accounting.observe(role, value, timestamp)

    def local_accounting_summary(self, now):
        if self.local_accounting is None or self.failed:
            return {"quality": "unknown", "accounting_complete": False,
                    "actual_consumed_g": None, "total_additions_upper_g": None,
                    "reason": self.local_accounting_error or "storage_unavailable"}
        day = now.astimezone(ZoneInfo(self.local_accounting.timezone)).date().isoformat()
        return self.local_accounting.summary(day)

    async def update_nutrition(self, method, data):
        async with self.lock:
            if not self.active or self.failed:
                raise ValueError("Nutrition recording unavailable")
            if method not in ("add_profile", "log_meal", "set_budget", "correct_meal"):
                raise ValueError("Unsupported nutrition operation")
            candidate = Nutrition(self.nutrition.snapshot())
            getattr(candidate, method)(**data)
            try:
                await self.nutrition_store.async_save(candidate.snapshot())
            except Exception:
                self.failed = True
                raise
            self.nutrition = candidate

    async def update_weight(self, method, data):
        async with self.lock:
            if not self.active:
                raise ValueError("Weight recording unavailable")
            if method not in ("record", "set_target", "set_loss_limit"):
                raise ValueError("Unsupported weight operation")
            candidate = WeightHistory(self.weight.snapshot())
            getattr(candidate, method)(**data)
            try:
                await self.weight_store.async_save(candidate.snapshot())
            except Exception:
                self.failed = True
                raise
            self.weight = candidate

    async def export_daily(self, start, end):
        async with self.lock:
            # Snapshot before moving CPU-heavy reporting off the event loop.
            nutrition = Nutrition(self.nutrition.snapshot())
            weight = WeightHistory(self.weight.snapshot())
            evidence = [dict(e) for e in self.ledger.events]
        return await self.hass.async_add_executor_job(
            csv_report, nutrition, weight, evidence, start, end, self.hass.config.time_zone)

    async def stop(self):
        self.active = False
        if self.alert_unsubscribe:
            self.alert_unsubscribe()
            self.alert_unsubscribe = None
        if self.flush_unsubscribe:
            self.flush_unsubscribe()
            self.flush_unsubscribe = None
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        if self.tasks:
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
        await self.flush()
