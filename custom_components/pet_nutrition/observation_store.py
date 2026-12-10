"""Local HA persistence for the observation ledger; never calls an actuator."""
import asyncio
import logging
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_state_change_event
from .configuration import SOURCE_KEYS
from .ledger import Ledger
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
        self.weight_store = Store(hass, 1, f"pet_nutrition_weight_{entry.entry_id}")
        self.lock = asyncio.Lock()
        self.unsubscribe = None
        self.tasks = set()
        self.active = False
        self.failed = False
        self.sources = {entry.data[k]: role for k, role in
                        zip(SOURCE_KEYS, ("bowl", "consumed", "dispensed"))
                        if entry.data.get(k)}

    async def start(self):
        self.ledger = Ledger(await self.store.async_load())
        self.nutrition = Nutrition(await self.nutrition_store.async_load())
        self.weight = WeightHistory(await self.weight_store.async_load())
        self.reconciler = Reconciler(
            self.ledger, consumed_source=self.entry.data.get(SOURCE_KEYS[1]))
        self.active = True
        self.unsubscribe = async_track_state_change_event(
            self.hass, list(self.sources), self.changed)
        # Start each session without claiming quantities across downtime.
        self.ledger.baselines.clear()
        for source in self.sources:
            state = self.hass.states.get(source)
            if state is not None:
                await self.record(source, state, state.last_updated.isoformat())
        await self.store.async_save(self.ledger.snapshot())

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
                try:
                    await self.store.async_save(self.ledger.snapshot())
                except Exception:
                    self.failed = True
                    _LOGGER.exception("Pet Nutrition ledger save failed; recording suspended")
                    raise

    async def update_nutrition(self, method, data):
        async with self.lock:
            if not self.active or self.failed:
                raise ValueError("Nutrition recording unavailable")
            if method not in ("add_profile", "log_meal", "set_budget"):
                raise ValueError("Unsupported nutrition operation")
            candidate = Nutrition(self.nutrition.snapshot())
            getattr(candidate, method)(**data)
            await self.nutrition_store.async_save(candidate.snapshot())
            self.nutrition = candidate

    async def update_weight(self, method, data):
        async with self.lock:
            if not self.active:
                raise ValueError("Weight recording unavailable")
            if method not in ("record", "set_target", "set_loss_limit"):
                raise ValueError("Unsupported weight operation")
            candidate = WeightHistory(self.weight.snapshot())
            getattr(candidate, method)(**data)
            await self.weight_store.async_save(candidate.snapshot())
            self.weight = candidate

    async def stop(self):
        self.active = False
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        if self.tasks:
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
