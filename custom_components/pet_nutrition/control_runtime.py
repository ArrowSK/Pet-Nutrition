"""HA lifecycle bridge for controlled-feeding development.

Production arming is deliberately unavailable until independent accounting,
local entity evidence and hardware gates are implemented and verified. Existing
observation entries never create a control runtime implicitly.
"""
import asyncio
from datetime import datetime, timezone, timedelta
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_time_interval
from .feeding_scheduler import FeedingScheduler
from .control_notifications import NotificationRouter, assess_control
from .feeding import UNRESOLVED

# Per-process exclusive ownership; journal is keyed by feeder, not pet entry.
OWNERS = "pet_nutrition_control_owners"


class ControlRuntime:
    """Explicit, isolated lifecycle bridge; injected providers for testability."""

    def __init__(self, hass, entry_id, device_id, *, interval_seconds, guard_seconds,
                 read_evidence, dispense, channels, reminder_seconds):
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("Explicit feeder identity required")
        import re
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", device_id):
            raise ValueError("Invalid registry identity")
        self.hass = hass
        self.entry_id = entry_id
        self.device_id = device_id
        self.interval = interval_seconds
        self.guard = guard_seconds
        self.read_evidence = read_evidence
        self.dispense = dispense
        self.channels = channels
        self.reminder = reminder_seconds
        self.store = Store(hass, 1, f"pet_nutrition_control_{device_id}")
        self.alert_store = Store(hass, 1, f"pet_nutrition_control_alerts_{device_id}")
        self.scheduler = None
        self.router = None
        self.unsubscribe = None
        self.active = False
        self.lock = asyncio.Lock()

    @staticmethod
    def clock():
        return datetime.now(timezone.utc).isoformat()

    async def start(self):
        async with self.lock:
            if self.active:
                return
            owners = self.hass.data.setdefault(OWNERS, {})
            if self.device_id in owners:
                raise RuntimeError("Feeder already has a control owner")
            owners[self.device_id] = self
            try:
                self.scheduler = FeedingScheduler(device_id=self.device_id,
                    save=self.store.async_save, dispense=self.dispense,
                    read_evidence=self.read_evidence, clock=self.clock,
                    evaluation_interval_seconds=self.interval,
                    native_guard_seconds=self.guard,
                    snapshot=await self.store.async_load())
                self.router = NotificationRouter(channels=self.channels,
                    save=self.alert_store.async_save, repeat_seconds=self.reminder,
                    snapshot=await self.alert_store.async_load())
                self.active = True
                self.unsubscribe = async_track_time_interval(
                    self.hass, self.periodic, timedelta(seconds=self.interval))
            except BaseException:
                self.active = False
                owners.pop(self.device_id, None)
                raise

    async def configure(self, plan, approval):
        async with self.lock:
            if not self.active:
                raise RuntimeError("Control runtime inactive")
            await self.scheduler.configure(plan, approval)

    async def arm(self):
        """Hard release gate: cannot arm through HA in this development build."""
        return False

    async def disarm(self):
        async with self.lock:
            if self.scheduler is not None:
                await self.scheduler.disarm()

    async def periodic(self, now):
        async with self.lock:
            if not self.active:
                return
            # This build intentionally never calls tick/dispense. Keep the
            # journal and approval visible, including unresolved prior commands.
            await self.scheduler.disarm()
            pending = any(row["status"] in UNRESOLVED
                          for row in self.scheduler.controller.records.values())
            active = assess_control(
                status={"reason": "development_gate", "armed": False,
                        "configured": self.scheduler.plan is not None},
                unresolved=pending,
                storage_healthy=not (self.scheduler.failed or self.scheduler.controller.failed),
                feeder={})
            # No recovery claim without affirmative evidence.
            await self.router.publish(active, now.isoformat())

    async def stop(self):
        async with self.lock:
            self.active = False
            if self.unsubscribe:
                self.unsubscribe()
                self.unsubscribe = None
            try:
                if self.scheduler:
                    await self.scheduler.disarm()
            finally:
                owners = self.hass.data.get(OWNERS, {})
                if owners.get(self.device_id) is self:
                    owners.pop(self.device_id, None)
