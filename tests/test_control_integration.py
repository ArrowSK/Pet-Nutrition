"""End-to-end synthetic controller, adapter, fallback and alert failure scenarios."""
import asyncio
import importlib
import sys
import types
from pathlib import Path
from datetime import datetime, timedelta
import copy
import unittest

package = types.ModuleType("pet_nutrition_control_integration_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
f = importlib.import_module(package.__name__ + ".feeding")
v = importlib.import_module(package.__name__ + ".fallback")
a = importlib.import_module(package.__name__ + ".feeding_adapter")
s = importlib.import_module(package.__name__ + ".feeding_scheduler")
n = importlib.import_module(package.__name__ + ".control_notifications")


class IntegratedFailures(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime.fromisoformat("2026-01-02T12:00:00+00:00")
        self.native = {"device_id":"synthetic", "mode":"Scheduled","enabled":True,
            "timezone":"Europe/Budapest","scheduled_limit":100,"slots":[
            {"time":"08:00","portions":2,"repeat":"1,2,3,4,5,6,7","enabled":True},
            {"time":"18:00","portions":1,"repeat":"1,2,3,4,5,6,7","enabled":True}]}
        _,_,digest = v.canonical_schedule(self.native)
        self.plan = f.FeedingPlan("synthetic","Europe/Budapest",digest,3,5,1,10,50,15,30,60)
        self.approval = v.FallbackApproval("synthetic",digest,3,"Europe/Budapest",
            self.now.isoformat(),"2026-01-01T10:00:00+00:00","synthetic",True)
        self.saved = None
        self.calls = []
        self.alerts = []
        self.available = True
        self.outcome = "ack"
        self.fail_after_command = False
        self.bowl = 5
        self.adapter = a.AtomicDispensingAdapter(a.AtomicBinding("synthetic","test_feeder","dispense"),
            available=lambda *args: self.available, invoke=self.invoke,
            timeout_seconds=1, ownership_lock=asyncio.Lock())
        self.scheduler = self.make()
        await self.scheduler.configure(self.plan,self.approval)

    async def invoke(self, domain, service, data):
        self.assertEqual((domain,service),("test_feeder","dispense"))
        self.assertTrue(any(row["status"]=="reserved" for row in self.saved["journal"]["records"].values()))
        self.calls.append(copy.deepcopy(data))
        if self.outcome=="timeout":
            raise TimeoutError()
        if self.outcome=="cancel":
            raise asyncio.CancelledError()
        return {"device_id":data["device_id"],"portions":data["portions"],"status":"acknowledged"}

    def make(self, snapshot=None):
        async def save(data):
            if self.fail_after_command and self.calls:
                raise OSError("synthetic disk failure")
            self.saved = copy.deepcopy(data)
        async def read():
            stamp=self.now.isoformat()
            return {**self.native,"timestamp":stamp}, f.FeedingEvidence(
                stamp,self.now.astimezone(s.ZoneInfo("Europe/Budapest")).date().isoformat(),
                "",False,False,False,True,True,True,self.bowl,0,0)
        return s.FeedingScheduler(device_id="synthetic",save=save,dispense=self.adapter,
            read_evidence=read,clock=lambda:self.now.isoformat(),
            evaluation_interval_seconds=300,native_guard_seconds=120,snapshot=snapshot)

    async def test_native_unchanged_and_duplicate_tick(self):
        before=copy.deepcopy(self.native)
        self.assertTrue(await self.scheduler.arm())
        await asyncio.gather(self.scheduler.tick(),self.scheduler.tick())
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.native,before)

    async def test_timeout_alert_and_next_day_restart(self):
        self.outcome="timeout"
        await self.scheduler.arm()
        result=await self.scheduler.tick()
        self.assertEqual(result["status"],"unknown")
        incidents=n.assess_control(status=result,unresolved=True,storage_healthy=True,feeder={})
        async def send(payload):
            self.alerts.append(payload)
            return True
        async def save(data):
            pass
        router=n.NotificationRouter(channels={"local":send},save=save,repeat_seconds=300)
        await router.publish(incidents,self.now.isoformat())
        self.assertIn("command_unknown",[x["key"] for x in self.alerts])
        self.scheduler=self.make(self.saved)
        self.now+=timedelta(days=1)
        self.assertFalse(await self.scheduler.arm())
        await self.scheduler.tick()
        self.assertEqual(len(self.calls),1)

    async def test_cancellation_reservation_survives(self):
        self.outcome="cancel"
        await self.scheduler.arm()
        with self.assertRaises(asyncio.CancelledError):
            await self.scheduler.tick()
        self.scheduler=self.make(self.saved)
        self.assertFalse(await self.scheduler.arm())
        self.assertEqual(len(self.calls),1)

    async def test_disk_failure_after_dispatch_blocks_restart(self):
        self.fail_after_command=True
        await self.scheduler.arm()
        with self.assertRaises(OSError):
            await self.scheduler.tick()
        self.assertFalse(self.scheduler.armed)
        self.scheduler=self.make(self.saved)
        self.assertFalse(await self.scheduler.arm())
        self.assertEqual(len(self.calls),1)

    async def test_missing_action_never_calls_transport(self):
        self.available=False
        await self.scheduler.arm()
        self.assertEqual((await self.scheduler.tick())["status"],"unknown")
        self.assertEqual(self.calls,[])

    async def test_native_drift_prevents_transport(self):
        await self.scheduler.arm()
        self.native["enabled"]=False
        await self.scheduler.tick()
        self.assertEqual(self.calls,[])
        self.assertFalse(self.scheduler.armed)

    async def test_reconciled_attempt_still_reserves_daily_budget(self):
        await self.scheduler.arm()
        await self.scheduler.tick()
        for i in range(2):
            key=list(self.scheduler.controller.records)[-1]
            await self.scheduler.reconcile(key,physically_confirmed=True,evidence_note="synthetic weighing",
                timestamp=self.now.isoformat())
            self.now+=timedelta(minutes=5)
            self.assertTrue(await self.scheduler.arm())
            await self.scheduler.tick()
        self.assertEqual(len(self.calls),2)
        self.assertEqual(self.scheduler.last_status["portions"],0)
