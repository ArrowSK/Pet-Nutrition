"""Synthetic readback only: no HA or network requests."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_evidence_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + ".feeding_evidence")
f = importlib.import_module(package.__name__ + ".feeding")
NOW = "2026-01-02T12:00:00+00:00"

class EvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.snapshot = {"device_id":"synthetic","timestamp":NOW,
            "timezone":"Europe/Budapest","mode":"Scheduled","enabled":True,
            "scheduled_limit":100,"slots":[{"time":"08:00","portions":3,
                "enabled":True,"repeat":"1,2,3,4,5,6,7"}]}
        async def read(device_id):
            self.assertEqual(device_id,"synthetic")
            return self.snapshot
        self.provider = m.NativeEvidenceProvider(device_id="synthetic",
            read_schedule=read,clock=lambda:NOW,max_age_seconds=60,timeout_seconds=1)

    async def test_valid_schedule_does_not_certify_accounting(self):
        _, evidence = await self.provider()
        self.assertFalse(evidence.accounting_complete)
        self.assertIsNone(evidence.external_extra_portions_upper)
        self.assertIsNone(evidence.bowl_g)

    async def test_vendor_claim_not_accepted(self):
        self.snapshot["accounting_complete"] = True
        _, evidence = await self.provider()
        self.assertFalse(evidence.accounting_complete)

    async def test_device_mismatch(self):
        self.snapshot["device_id"] = "other"
        self.assertEqual(await self.provider(), (None,None))

    async def test_stale_readback(self):
        self.snapshot["timestamp"] = "2026-01-02T11:00:00+00:00"
        self.assertEqual(await self.provider(), (None,None))

    async def test_unavailable_transport(self):
        async def fail(device):
            raise TimeoutError()
        self.provider.read_schedule = fail
        self.assertEqual(await self.provider(), (None,None))

    async def test_valid_readback_cannot_enable_dispatch(self):
        _, evidence = await self.provider()
        plan = f.FeedingPlan("synthetic","Europe/Budapest",
            evidence.native_schedule_fingerprint,3,5,1,10,50,15,30,60)
        self.assertEqual(f.decision(plan,evidence,{},NOW,armed=True)["portions"],0)
