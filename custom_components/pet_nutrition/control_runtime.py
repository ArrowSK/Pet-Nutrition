"""Serialized lifecycle, diagnostic refresh and one-shot supervised control."""

import asyncio
from datetime import datetime, timezone, timedelta
from .persistence import Store
from homeassistant.helpers.event import async_track_time_interval
from .feeding_scheduler import FeedingScheduler
from .control_notifications import NotificationRouter, assess_control
from .feeding import UNRESOLVED

# Per-process exclusive ownership; journal is keyed by feeder, not pet entry.
OWNERS = "pet_nutrition_control_owners"


class ControlRuntime:
    """Explicit, isolated lifecycle bridge; injected providers for testability."""

    def __init__(
        self,
        hass,
        entry_id,
        device_id,
        *,
        interval_seconds,
        guard_seconds,
        read_evidence,
        dispense,
        channels,
        reminder_seconds,
    ):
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
        self.refresh = None
        self.activation = None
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
                self.scheduler = FeedingScheduler(
                    device_id=self.device_id,
                    save=self.store.async_save,
                    dispense=self.dispense,
                    read_evidence=self.read_evidence,
                    clock=self.clock,
                    evaluation_interval_seconds=self.interval,
                    native_guard_seconds=self.guard,
                    snapshot=await self.store.async_load(),
                )
                self.router = NotificationRouter(
                    channels=self.channels,
                    save=self.alert_store.async_save,
                    repeat_seconds=self.reminder,
                    snapshot=await self.alert_store.async_load(),
                )
                self.active = True
                self.unsubscribe = async_track_time_interval(
                    self.hass, self.periodic, timedelta(seconds=self.interval)
                )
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
        async with self.lock:
            if not self.active or self.activation is None or self.router.failed:
                return False
            await self.refresh(datetime.now(timezone.utc))
            if not self.activation.get("can_arm") or not await self.scheduler.arm():
                return False
            self.activation.update(armed=True, can_arm=False)
            self.armed_at = datetime.now(timezone.utc)
            return True

    async def disarm(self):
        async with self.lock:
            if self.scheduler is not None:
                await self.scheduler.disarm()
                if self.activation is not None:
                    self.activation["armed"] = False

    async def periodic(self, now):
        async with self.lock:
            if not self.active:
                return
            status, feeder, resolved = {}, {}, set()
            was_armed = self.scheduler.armed
            try:
                if was_armed:
                    age = (datetime.now(timezone.utc) - self.armed_at).total_seconds()
                    if 0 <= age <= self.interval * 2:
                        await self.scheduler.tick()
                    await self.scheduler.disarm()
                if self.refresh is not None:
                    status, feeder, resolved = await self.refresh(now)
            except Exception:
                await self.scheduler.disarm()
                status = {"reason": "evidence_unavailable"}
            pending = any(
                row["status"] in UNRESOLVED
                for row in self.scheduler.controller.records.values()
            )
            active = assess_control(
                status=status,
                unresolved=pending,
                storage_healthy=not (
                    self.scheduler.failed or self.scheduler.controller.failed
                ),
                feeder=feeder,
            )
            if status.get("reason") == "storage_failure":
                active.add("storage_failure")
            if not was_armed or pending:
                active.discard("control_suspended")
            if not pending:
                resolved.add("command_unknown")
            try:
                await self.router.publish(
                    active, now.isoformat(), resolved=resolved - active
                )
            except BaseException:
                await self.scheduler.disarm()
                raise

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
