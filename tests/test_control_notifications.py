"""Synthetic notifications and watchdog only."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_notification_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
n = importlib.import_module(package.__name__ + ".control_notifications")
w = importlib.import_module(package.__name__ + ".outage_watchdog")
NOW = "2026-01-02T12:00:00+00:00"
LATER = "2026-01-02T12:10:00+00:00"

class PolicyTests(unittest.TestCase):
    def test_unknown_not_hardware_fault(self):
        self.assertEqual(n.assess_control(status={}, unresolved=False, storage_healthy=True, feeder={}), set())

    def test_drift_and_uncertain_command(self):
        self.assertEqual(n.assess_control(status={"reason":"schedule_changed"}, unresolved=True,
            storage_healthy=True, feeder={}), {"fallback_changed","command_unknown"})

    def test_reported_faults(self):
        self.assertEqual(n.assess_control(status={}, unresolved=False, storage_healthy=False,
            feeder={"online":False,"healthy":False,"battery_low":True,"reservoir_low":True,"baseline_missed":True}),
            {"storage_failure","feeder_offline","feeder_fault","battery_low","reservoir_low","baseline_missed"})

class RouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sent, self.saved = [], []
        async def send(payload):
            self.sent.append(payload)
            return True
        async def save(data):
            self.saved.append(data)
        self.router = n.NotificationRouter(channels={"local":send},save=save,repeat_seconds=300)

    async def test_cooldown_and_restart(self):
        await self.router.publish({"command_unknown"},NOW)
        await self.router.publish({"command_unknown"},NOW)
        self.assertEqual(len(self.sent),1)
        self.router = n.NotificationRouter(channels=self.router.channels, save=self.router.save,
            repeat_seconds=300,snapshot=self.saved[-1])
        await self.router.publish({"command_unknown"},NOW)
        self.assertEqual(len(self.sent),1)
        await self.router.publish({"command_unknown"},LATER)
        self.assertEqual(len(self.sent),2)

    async def test_recovery_requires_positive_evidence(self):
        await self.router.publish({"feeder_offline"},NOW)
        await self.router.publish(set(),LATER)
        self.assertEqual(len(self.sent),1)
        await self.router.publish(set(),LATER,resolved={"feeder_offline"})
        self.assertTrue(self.sent[-1]["recovery"])
        self.assertEqual(self.router.delivery["local"],{})

    async def test_failed_channel_independent(self):
        async def fail(payload):
            return False
        self.router.channels["telegram"]=fail
        result=await self.router.publish({"storage_failure"},NOW)
        self.assertTrue(result[("local","storage_failure")])
        self.assertFalse(result[("telegram","storage_failure")])
        self.assertEqual(self.router.delivery["telegram"],{})

    async def test_opt_out(self):
        self.router.channels={}
        await self.router.publish({"storage_failure"},NOW)
        self.assertEqual(self.sent,[])

    async def test_journal_failure_stops_delivery(self):
        async def broken(data):
            raise OSError()
        self.router.save=broken
        with self.assertRaises(OSError):
            await self.router.publish({"storage_failure"},NOW)
        with self.assertRaises(RuntimeError):
            await self.router.publish({"storage_failure"},LATER)

class WatchdogTests(unittest.TestCase):
    def test_outage_and_recovery(self):
        x=w.OutageWatchdog(failures_required=2,successes_required=2)
        self.assertEqual(x.observe(False,NOW)["active"],set())
        self.assertEqual(x.observe(False,LATER)["active"],{"ha_unreachable"})
        x=w.OutageWatchdog(failures_required=2,successes_required=2,snapshot=x.snapshot())
        self.assertEqual(x.observe(True,"2026-01-02T12:11:00+00:00")["active"],{"ha_unreachable"})
        self.assertIn("ha_unreachable",x.observe(True,"2026-01-02T12:12:00+00:00")["resolved"])

    def test_unknown_and_duplicate_do_not_create_false_outage(self):
        x=w.OutageWatchdog(failures_required=2,successes_required=2)
        x.observe(False,NOW)
        self.assertEqual(x.observe(False,NOW)["active"],set())
        self.assertEqual(x.observe(None,LATER)["active"],{"watchdog_unknown"})
