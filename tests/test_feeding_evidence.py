"""Manufacturer-independent local sensor fixtures."""
import importlib
import sys
import types
from pathlib import Path
import unittest
package=types.ModuleType("pet_nutrition_evidence_test")
package.__path__=[str(Path(__file__).parents[1]/"custom_components/pet_nutrition")]
sys.modules[package.__name__]=package
m=importlib.import_module(package.__name__+".feeding_evidence")
l=importlib.import_module(package.__name__+".local_sources")
f=importlib.import_module(package.__name__+".feeding")
NOW="2026-01-02T12:00:00+00:00"

class EvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.snapshot={"device_id":"synthetic","timestamp":NOW,"timezone":"Europe/Budapest",
            "mode":"Scheduled","enabled":True,"scheduled_limit":100,
            "slots":[{"time":"08:00","portions":3,"enabled":True,"repeat":"1,2,3,4,5,6,7"}]}
        self.states={"sensor.any_bowl":{"state":"0.015","unit":"kg","timestamp":NOW},
            "sensor.any_total":{"state":"30","unit":"g","timestamp":NOW,"state_class":"total_increasing"}}
        self.provider=m.LocalEvidenceProvider(device_id="synthetic",
            sources=l.LocalSources("sensor.any_bowl","sensor.any_total"),
            read_state=self.states.get,declared_schedule=self.snapshot,clock=lambda:NOW,max_age_seconds=60)

    async def test_local_bowl_and_counter(self):
        _,evidence=await self.provider()
        self.assertEqual(evidence.bowl_g,15)
        self.assertEqual(self.provider.last_observations["dispensed_total_entity"],30)
        self.assertFalse(evidence.accounting_complete)

    async def test_stale_bowl_unknown(self):
        self.states["sensor.any_bowl"]["timestamp"]="2026-01-02T10:00:00+00:00"
        _,evidence=await self.provider()
        self.assertIsNone(evidence.bowl_g)

    async def test_manual_schedule_not_freshened(self):
        self.snapshot["timestamp"]="2026-01-01T10:00:00+00:00"
        snapshot,_=await self.provider()
        self.assertEqual(snapshot["timestamp"],self.snapshot["timestamp"])

    async def test_no_dispensing_from_unverified_local_sources(self):
        _,evidence=await self.provider()
        plan=f.FeedingPlan("synthetic","Europe/Budapest",evidence.native_schedule_fingerprint,3,5,1,10,50,15,30,60)
        self.assertEqual(f.decision(plan,evidence,{},NOW,armed=True)["portions"],0)

    def test_bowl_movement_not_consumption(self):
        self.assertEqual(l.bowl_movement(20,10,noise_g=2),
            {"increase_g":0,"decrease_g":10,"quality":"estimated_net_movement"})

    def test_duplicate_roles(self):
        with self.assertRaises(ValueError):
            l.LocalSources("sensor.same","sensor.same")

    def test_accounting_without_coverage_unknown(self):
        result=l.conservative_daily_accounting(total_dispensed_upper_g=20,portion_upper_g=12,
            portion_lower_g=8,all_sources_covered=False,same_day=True,continuity_verified=True)
        self.assertFalse(result["complete"])

    def test_conservative_bound_no_subtraction(self):
        result=l.conservative_daily_accounting(total_dispensed_upper_g=20,portion_upper_g=12,
            portion_lower_g=8,all_sources_covered=True,same_day=True,continuity_verified=True)
        self.assertEqual(result["external_extra_portions_upper"],3)
