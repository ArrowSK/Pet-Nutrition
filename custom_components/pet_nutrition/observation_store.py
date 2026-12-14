"""Local HA persistence for the observation ledger; never calls an actuator."""

import asyncio
import logging
from datetime import datetime
from homeassistant.helpers.event import async_track_time_interval
from datetime import timedelta
from .reporting import csv_report
from .alerts import AlertJournal, assess, settings
from .delivery import channels
from zoneinfo import ZoneInfo
from .persistence import Store
from homeassistant.helpers.event import async_track_state_change_event
from .configuration import SOURCE_KEYS
from .ledger import Ledger
from .sources import Observations
from .history import History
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
        self.reports=Observations(hass,entry)
        self.diary={}
        self.diary_lock=asyncio.Lock()
        self.lock = asyncio.Lock()
        self.notify_lock = asyncio.Lock()
        self.unsubscribe = None
        self.flush_unsubscribe = None
        self.dirty = False
        self.tasks = set()
        self.active = False
        self.failed = False
        self.local_accounting = None
        self.local_accounting_error = None
        self.sources = {
            entry.data[k]: role
            for k, role in zip(SOURCE_KEYS, ("bowl", "consumed", "dispensed"))
            if entry.data.get(k)
        }

    async def start(self):
        saved = await self.store.async_load()
        self.archives = dict((saved or {}).get("archives", {}))
        self.ledger = await self.hass.async_add_executor_job(Ledger, saved)
        history = (saved or {}).get("history")
        self.history = History(self.hass.config.time_zone, history)
        for month, digest in self.archives.items():
            archive = await self.archive_store(month).async_load()
            if archive is None or self.digest(archive) != digest:
                raise ValueError("Missing or damaged Pet Nutrition archive")
            restored = History(self.hass.config.time_zone, archive["history"])
            self.history.days.update(restored.days)
            if saved.get("local_accounting"):
                saved["local_accounting"]["days"].update(archive["movements"])
        await self.hass.async_add_executor_job(self.history.compact, self.ledger)
        self.energy_density = self.entry.data.get("dry_energy_density")
        # Store derived accounting in the same snapshot as its source ledger.
        # The source binding and timezone are part of its identity; never mix series.
        identity = hashlib.sha256(
            json.dumps(self.sources, sort_keys=True).encode()
        ).hexdigest()
        try:
            self.local_accounting = LocalAccounting(
                source_id=identity,
                timezone=self.hass.config.time_zone,
                max_gap_seconds=900,
                noise_g=2.0,
                snapshot=saved.get("local_accounting") if saved else None,
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            self.local_accounting_error = "stored_accounting_unavailable"
            _LOGGER.warning(
                "Local accounting unavailable; preserving existing observation ledger"
            )
        self._retained_accounting = saved.get("local_accounting") if saved else None
        self.nutrition = Nutrition(await self.nutrition_store.async_load())
        self.weight = WeightHistory(await self.weight_store.async_load())
        self.alert_journal = AlertJournal(await self.alert_store.async_load())
        self.reconciler = Reconciler(
            self.ledger,
            timezone=self.hass.config.time_zone,
            consumed_source=self.entry.data.get(SOURCE_KEYS[1]),
        )
        self.active = True
        self.unsubscribe = async_track_state_change_event(
            self.hass, list(self.sources), self.changed
        )
        # Start each session without claiming quantities across downtime.
        self.ledger.baselines.clear()
        self.dirty = True
        for source in self.sources:
            state = self.hass.states.get(source)
            if state is not None:
                # Seed only a baseline, never a fresh observation or counter delta.
                role = self.sources[source]
                value = grams(state.state, state.attributes.get("unit_of_measurement"))
                if value is not None and (
                    role == "bowl"
                    or state.attributes.get("state_class") == "total_increasing"
                ):
                    self.ledger.baselines[role] = {
                        "source": source,
                        "grams": value,
                        "timestamp": state.last_updated.isoformat(),
                    }
        # Do not infer counter changes across downtime: first post-start counter
        # event re-baselines even if the cached HA state was valid.
        for role in ("consumed", "dispensed"):
            self.ledger.baselines.pop(role, None)
        await self.flush()
        self.flush_unsubscribe = async_track_time_interval(
            self.hass, self.periodic_flush, timedelta(seconds=60)
        )
        self.alert_unsubscribe = async_track_time_interval(
            self.hass, self.periodic_alerts, timedelta(minutes=5)
        )

    def archive_store(self, month):
        if datetime.strptime(month, "%Y-%m").strftime("%Y-%m") != month:
            raise ValueError("Invalid archive month")
        return Store(
            self.hass, 1, f"pet_nutrition_archive_{self.entry.entry_id}_{month}"
        )

    @staticmethod
    def digest(data):
        return hashlib.sha256(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    async def seal_history(self, snapshot):
        """Write closed months first. Only the atomic hot checkpoint commits references."""
        summary = snapshot["history"]
        movements = snapshot.get("local_accounting", {}).get("days", {})
        cutoff = min(
            [datetime.now(self.history.zone).strftime("%Y-%m")]
            + [self.history.day(e["timestamp"])[:7] for e in snapshot["events"]]
        )
        refs = dict(self.archives)
        months = {day[:7] for day in (*summary["days"], *movements)}
        for month in sorted(months):
            if month >= cutoff and month not in refs:
                continue

            def take(rows):
                return {d: rows.pop(d) for d in list(rows) if d[:7] == month}

            archive = {
                "history": {**summary, "days": take(summary["days"])},
                "movements": take(movements),
            }
            if month not in refs:
                await self.archive_store(month).async_save(archive)
                refs[month] = self.digest(archive)
        snapshot["archives"] = refs

    def daily(self, day):
        return self.nutrition.daily(
            day, self.history.zone.key, self.history.evidence(self.ledger, day)
        )

    def alert_status(self, now):
        tz = self.hass.config.time_zone
        today = now.astimezone(ZoneInfo(tz)).date().isoformat()
        bowl = self.ledger.baselines.get("bowl")
        if bowl and (state := self.hass.states.get(bowl["source"])) is not None:
            bowl = {**bowl, "timestamp": state.last_reported.isoformat()}
        return assess(
            options=self.entry.options,
            now=now.isoformat(),
            bowl=bowl,
            daily=self.daily(today),
            weight=self.weight.summary(now.isoformat(), tz),
            storage_healthy=self.active and not self.failed,
        )

    async def periodic_alerts(self, now):
        async with self.notify_lock:
            if not self.active:
                return
            config = settings(self.entry.options)
            alerts = self.alert_status(now)["alerts"]
            candidate = AlertJournal(self.alert_journal.snapshot())
            stamp = now.isoformat()
            for channel, send in channels(self.hass, self.entry).items():
                for key, alert in alerts.items():
                    # Ordinary bowl movements remain visible in diagnostics only.
                    if key == "unreconciled" or (
                        channel != "local" and key == "weight_stale"
                    ):
                        continue
                    ident = key if channel == "local" else channel + "." + key
                    if not candidate.due([ident], stamp, config["cooldown_minutes"]):
                        continue
                    try:
                        if await send(
                            {
                                "key": key,
                                "message": alert["message"],
                                "severity": alert["category"],
                                "recovery": False,
                            }
                        ):
                            candidate.mark(ident, stamp)
                    except Exception:
                        _LOGGER.warning(
                            "Notification transport failed; retry at next check"
                        )
            if candidate.sent != self.alert_journal.sent:
                self.alert_journal = candidate
                try:
                    await self.alert_store.async_save(candidate.snapshot())
                except Exception:
                    _LOGGER.exception("Pet Nutrition alert history could not be saved")

    async def periodic_flush(self, now):
        await self.flush()

    async def flush(self):
        async with self.lock:
            if not self.dirty or self.failed:
                return
            try:
                self.history.compact(self.ledger)
                snapshot = self.ledger.snapshot()
                snapshot["history"] = self.history.snapshot()
                if self.local_accounting is not None:
                    snapshot["local_accounting"] = self.local_accounting.snapshot()
                elif self._retained_accounting is not None:
                    snapshot["local_accounting"] = {
                        **self._retained_accounting,
                        "days": dict(self._retained_accounting["days"]),
                    }
                await self.seal_history(snapshot)
                await self.store.async_save(snapshot)
                self.archives = snapshot["archives"]
                self.dirty = False
            except Exception:
                self.failed = True
                _LOGGER.exception(
                    "Pet Nutrition ledger save failed; recording suspended"
                )
                raise

    @callback
    def changed(self, event):
        if not self.active or self.failed:
            return
        source = event.data["entity_id"]
        state = event.data.get("new_state")
        task = self.hass.async_create_task(
            self.record(source, state, event.time_fired.isoformat())
        )
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def record(self, source, state, timestamp):
        async with self.lock:
            if self.failed:
                return
            if self.history.day(timestamp)[:7] in self.archives:
                _LOGGER.warning("Rejected late observation in a sealed month")
                return
            role = self.sources[source]
            value = None
            if state is not None:
                if (
                    role == "bowl"
                    or state.attributes.get("state_class") == "total_increasing"
                ):
                    value = grams(
                        state.state, state.attributes.get("unit_of_measurement")
                    )
            if self.reconciler.observe(role, source, value, timestamp):
                self.dirty = True
                self.history.compact(self.ledger)
                if self.local_accounting is not None:
                    self.local_accounting.observe(role, value, timestamp)

    def local_accounting_summary(self, now):
        if self.local_accounting is None or self.failed:
            return {
                "quality": "unknown",
                "accounting_complete": False,
                "actual_consumed_g": None,
                "total_additions_upper_g": None,
                "reason": self.local_accounting_error or "storage_unavailable",
            }
        day = (
            now.astimezone(ZoneInfo(self.local_accounting.timezone)).date().isoformat()
        )
        return self.local_accounting.summary(day)

    async def update_nutrition(self, method, data):
        async with self.lock:
            if not self.active or self.failed:
                raise ValueError("Nutrition recording unavailable")
            if method not in ("add_profile", "log_meal", "set_budget", "correct_meal", "quick_meal"):
                raise ValueError("Unsupported nutrition operation")
            candidate = Nutrition(self.nutrition.snapshot())
            getattr(candidate, method)(**data)
            try:
                await self.nutrition_store.async_save(candidate.snapshot())
            except Exception:
                self.failed = True
                raise
            self.nutrition = candidate
            self.reports.refresh()

    async def update_weight(self, method, data):
        async with self.lock:
            if not self.active or self.failed:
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
            evidence = [dict(e) for e in self.history.evidence(self.ledger)]
        return await self.hass.async_add_executor_job(
            csv_report,
            nutrition,
            weight,
            evidence,
            start,
            end,
            self.hass.config.time_zone,
            self.reports.days,
        )

    async def stop(self):
        self.active = False
        await self.reports.stop()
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
