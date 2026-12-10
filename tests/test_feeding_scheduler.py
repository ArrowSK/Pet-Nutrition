"""Synthetic clock, storage and feeder; no HA or network access."""
import importlib
import sys
import types
from pathlib import Path
from dataclasses import replace
from datetime import datetime, timedelta
import unittest

package = types.ModuleType("pet_nutrition_scheduler_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
s = importlib.import_module(package.__name__ + ".feeding_scheduler")
f = importlib.import_module(package.__name__ + ".feeding")
v = importlib.import_module(package.__name__ + ".fallback")


class SchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime.fromisoformat("2026-01-02T12:00:00+00:00")
        self.saved, self.calls = [], []
        self.native = {"device_id": "synthetic", "mode": "Scheduled", "enabled": True,
            "timezone": "Europe/Budapest", "scheduled_limit": 100, "slots": [
                {"time": "08:00", "portions": 2, "repeat": "1,2,3,4,5,6,7", "enabled": True},
                {"time": "18:00", "portions": 1, "repeat": "1,2,3,4,5,6,7", "enabled": True}]}
        _, _, digest = v.canonical_schedule(self.native)
        self.plan = f.FeedingPlan("synthetic", "Europe/Budapest", digest, 3, 5, 1, 10, 50, 15, 30, 60)
        self.approval = v.FallbackApproval("synthetic", digest, 3, "Europe/Budapest",
            self.now.isoformat(), "2026-01-01T10:00:00+00:00", "synthetic offline test", True)
        self.bowl = 5
        self.complete = True
        self.ack = True
        self.stale = False
        self.scheduler = self.make()
        await self.scheduler.configure(self.plan, self.approval)

    def make(self, snapshot=None):
        async def save(data):
            self.saved.append(data)
        async def dispense(portions):
            self.calls.append(portions)
            assert any(r["status"] == "reserved" for r in self.saved[-1]["journal"]["records"].values())
            return self.ack
        async def read():
            stamp = (self.now - timedelta(hours=1) if self.stale else self.now).isoformat()
            return {**self.native, "timestamp": stamp}, f.FeedingEvidence(
                stamp, self.now.astimezone(s.ZoneInfo("Europe/Budapest")).date().isoformat(),
                "untrusted", False, False, False, True, self.complete, True, self.bowl, 0, 0)
        return s.FeedingScheduler(device_id="synthetic", save=save, dispense=dispense,
            read_evidence=read, clock=lambda: self.now.isoformat(),
            evaluation_interval_seconds=300, native_guard_seconds=120, snapshot=snapshot)

    async def test_configure_and_restart_disarmed(self):
        await self.scheduler.tick()
        self.assertEqual(self.calls, [])
        self.scheduler = self.make(self.saved[-1])
        self.assertEqual(self.scheduler.plan, self.plan)
        self.assertFalse(self.scheduler.armed)

    async def test_arm_no_dispatch_then_tick(self):
        self.assertTrue(await self.scheduler.arm())
        self.assertEqual(self.calls, [])
        self.assertEqual((await self.scheduler.tick())["status"], "acknowledged")
        self.assertEqual(self.calls, [1])
        self.assertFalse(self.scheduler.armed)

    async def test_schedule_drift_disarms(self):
        self.assertTrue(await self.scheduler.arm())
        self.native["scheduled_limit"] = 110
        self.assertEqual((await self.scheduler.tick())["reason"], "schedule_changed")
        self.assertFalse(self.scheduler.armed)
        self.assertEqual(self.calls, [])

    async def test_native_meal_guard(self):
        self.assertTrue(await self.scheduler.arm())
        self.now = datetime.fromisoformat("2026-01-02T16:59:00+00:00") + timedelta(hours=0)
        # 17:59 Budapest; near the native 18:00 meal.
        self.assertEqual((await self.scheduler.tick())["reason"], "native_meal_guard")
        self.assertEqual(self.calls, [])

    async def test_unknown_survives_restart(self):
        self.ack = False
        await self.scheduler.arm()
        self.assertEqual((await self.scheduler.tick())["status"], "unknown")
        self.scheduler = self.make(self.saved[-1])
        self.now += timedelta(days=1)
        self.assertFalse(await self.scheduler.arm())
        self.assertEqual(self.calls, [1])

    async def test_same_opportunity_not_replayed(self):
        await self.scheduler.arm()
        await self.scheduler.tick()
        key = next(iter(self.scheduler.controller.records))
        await self.scheduler.reconcile(key, physically_confirmed=True,
            evidence_note="synthetic independent weighing", timestamp=self.now.isoformat())
        self.scheduler = self.make(self.saved[-1])
        self.assertTrue(await self.scheduler.arm())
        self.assertEqual((await self.scheduler.tick())["reason"], "evaluation_already_processed")
        self.assertEqual(self.calls, [1])

    async def test_skip_elapsed_opportunities(self):
        await self.scheduler.arm()
        self.now += timedelta(hours=2)
        await self.scheduler.tick()
        self.assertEqual(self.calls, [1])

    async def test_incomplete_accounting_blocks(self):
        self.complete = False
        self.assertFalse(await self.scheduler.arm())
        self.assertEqual(self.calls, [])

    async def test_stale_evidence_disarms(self):
        await self.scheduler.arm()
        self.stale = True
        await self.scheduler.tick()
        self.assertFalse(self.scheduler.armed)
        self.assertEqual(self.calls, [])

    async def test_storage_failure_prevents_dispatch(self):
        await self.scheduler.arm()
        async def broken(data):
            raise OSError("synthetic failure")
        self.scheduler.save = broken
        with self.assertRaises(OSError):
            await self.scheduler.tick()
        self.assertFalse(self.scheduler.armed)
        self.assertEqual(self.calls, [])

    async def test_future_reconciliation_rejected(self):
        await self.scheduler.arm()
        await self.scheduler.tick()
        key = next(iter(self.scheduler.controller.records))
        with self.assertRaises(ValueError):
            await self.scheduler.reconcile(key, physically_confirmed=True,
                evidence_note="synthetic", timestamp=(self.now+timedelta(days=1)).isoformat())

    async def test_plan_change_with_pending_command_rejected(self):
        await self.scheduler.arm()
        await self.scheduler.tick()
        with self.assertRaises(ValueError):
            await self.scheduler.configure(self.plan, self.approval)
