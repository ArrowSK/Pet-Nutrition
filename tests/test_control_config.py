"""Synthetic settings drafts; never execute an action."""
import importlib,sys,types
from pathlib import Path
import unittest
package=types.ModuleType("pet_nutrition_control_config_test")
package.__path__=[str(Path(__file__).parents[1]/"custom_components/pet_nutrition")]
sys.modules[package.__name__]=package
m=importlib.import_module(package.__name__+".control_config")
NOW="2026-01-02T12:00:00+00:00"
class DraftTests(unittest.TestCase):
    def setUp(self):
        self.data=dict(device_id="synthetic",action_kind="fixed_button",
            button_entity="button.synthetic_feed",fixed_portions=1,action_reviewed=True,
            timezone="Europe/Budapest",daily_meals="08:00 2\n18:00 1",
            fallback_adequate=True,offline_test_confirmed=True,
            offline_test_at="2026-01-01T10:00:00+00:00",offline_test_reference="synthetic",
            approval_expires_at="2026-02-01T10:00:00+00:00",daily_ceiling_portions=5,
            max_extra_per_command=1,portion_upper_g=10,approved_daily_dry_g=50,
            refill_below_g=15,bowl_ceiling_g=30,max_evidence_age_seconds=60)
    def build(self,**changes):
        return m.build_control_draft({**self.data,**changes},now=NOW,
            action_exists=lambda *a:True,target_matches=lambda b:True)
    def test_generic_button_without_native_limit(self):
        draft=self.build()
        self.assertEqual(draft["plan"]["baseline_portions"],3)
        self.assertIsNone(draft["fallback"]["native_schedule"]["scheduled_limit"])
        self.assertFalse(draft["armed"])
        self.assertFalse(m.readiness(draft)["can_arm"])
    def test_generic_quantity_action(self):
        draft=self.build(action_kind="quantity_action",quantity_action="synthetic.dispense",
            portions_field="servings")
        self.assertEqual(draft["binding"]["domain"],"synthetic")
    def test_invalid_fallback(self):
        for changes in ({"fallback_adequate":False},{"offline_test_confirmed":False},
                        {"daily_meals":"08:00 2\n08:00 1"},
                        {"approval_expires_at":"2026-01-01T00:00:00+00:00"}):
            with self.assertRaises(ValueError):
                self.build(**changes)
    def test_invalid_allowance(self):
        with self.assertRaises(ValueError):
            self.build(approved_daily_dry_g=20)
    def test_fixed_quantity_mismatch(self):
        with self.assertRaises(ValueError):
            self.build(max_extra_per_command=2)
    def test_unavailable_action(self):
        with self.assertRaises(ValueError):
            m.build_control_draft(self.data,now=NOW,action_exists=lambda *a:False,target_matches=lambda b:True)
    def test_wrong_target(self):
        with self.assertRaises(ValueError):
            m.build_control_draft(self.data,now=NOW,action_exists=lambda *a:True,target_matches=lambda b:False)
