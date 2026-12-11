"""Synthetic persistent accounting tests."""
import importlib,sys,types
from pathlib import Path
import unittest
package=types.ModuleType("pet_nutrition_local_accounting_test")
package.__path__=[str(Path(__file__).parents[1]/"custom_components/pet_nutrition")]
sys.modules[package.__name__]=package
m=importlib.import_module(package.__name__+".local_accounting")
class Tests(unittest.TestCase):
    def make(self,snapshot=None):
        return m.LocalAccounting(source_id="synthetic",timezone="Europe/Budapest",max_gap_seconds=300,noise_g=2,snapshot=snapshot)
    def test_movements_and_counters_separate(self):
        a=self.make()
        for role,before,after in [("bowl",10,30),("dispensed",100,120),("consumed",10,15)]:
            a.observe(role,before,"2026-01-02T12:00:00+00:00")
            a.observe(role,after,"2026-01-02T12:01:00+00:00")
        r=a.summary("2026-01-02")
        self.assertEqual(r["bowl_increase_g"],20)
        self.assertEqual(r["dispensed_reported_g"],20)
        self.assertFalse(r["accounting_complete"])
    def test_restart_no_delta(self):
        a=self.make()
        a.observe("bowl",10,"2026-01-02T12:00:00+00:00")
        b=self.make(a.snapshot())
        b.observe("bowl",30,"2026-01-02T12:01:00+00:00")
        self.assertEqual(b.summary("2026-01-02")["bowl_increase_g"],0)
    def test_counter_reset(self):
        a=self.make()
        a.observe("dispensed",100,"2026-01-02T12:00:00+00:00")
        a.observe("dispensed",0,"2026-01-02T12:01:00+00:00")
        self.assertEqual(a.summary("2026-01-02")["dispensed_reported_g"],0)


    def test_old_sample_after_gap_and_restart_rejected(self):
        a=self.make()
        a.observe("bowl",10,"2026-01-02T12:00:00+00:00")
        a.observe("bowl",None,"2026-01-02T12:02:00+00:00")
        b=self.make(a.snapshot())
        self.assertFalse(b.observe("bowl",20,"2026-01-02T12:01:00+00:00"))
        self.assertTrue(b.observe("bowl",30,"2026-01-02T12:03:00+00:00"))
        self.assertEqual(b.summary("2026-01-02")["bowl_increase_g"],0)

    def test_long_gap_no_delta(self):
        a=self.make()
        a.observe("bowl",10,"2026-01-02T12:00:00+00:00")
        a.observe("bowl",30,"2026-01-02T12:10:00+00:00")
        self.assertEqual(a.summary("2026-01-02")["bowl_increase_g"],0)
