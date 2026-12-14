"""Synthetic advisory policy and structural no-actuator tests."""
import ast
import importlib
import sys
import types
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1] / "custom_components/pet_nutrition"
package = types.ModuleType("pet_nutrition_advisory_test")
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
module = importlib.import_module(package.__name__ + ".advisory")
advisory_status = module.advisory_status


class AdvisoryTests(unittest.TestCase):
    def setUp(self):
        self.options = {"operating_mode": "advisory"}
        self.daily = {"budget_kcal": 180, "complete": True, "uncertain_events": 0}
        self.weight = {"rapid_loss_flag": False, "days_since_observation": 2}

    def test_default_and_invalid_modes_fail_closed(self):
        for options in ({}, {"operating_mode": "controlled"}, {"operating_mode": None}):
            r = advisory_status(options, {}, {})
            self.assertEqual(r["mode"], "observation")
            self.assertEqual(r["status"], "observation_only")
            self.assertFalse(r["review_steps"])

    def test_incomplete_intake_blocks(self):
        self.daily["complete"] = False
        r = advisory_status(self.options, self.daily, self.weight)
        self.assertIn("intake_incomplete", r["reasons"])
        self.assertIsNone(r["feeding_quantity_g"])

    def test_missing_budget_and_weight(self):
        r = advisory_status(self.options, {}, {})
        self.assertEqual(r["status"], "review_required")
        self.assertIn("budget_missing", r["reasons"])
        self.assertIn("weight_safety_unknown", r["reasons"])
        self.assertIn("weight_stale", r["reasons"])

    def test_storage_and_rapid_loss(self):
        self.weight["rapid_loss_flag"] = True
        r = advisory_status(self.options, self.daily, self.weight, storage_healthy=False)
        self.assertIn("storage_unavailable", r["reasons"])
        self.assertIn("weight_threshold_exceeded", r["reasons"])

    def test_complete_still_no_command(self):
        r = advisory_status(self.options, self.daily, self.weight)
        self.assertEqual(r["status"], "owner_review_only")
        self.assertIsNone(r["feeding_quantity_g"])
        self.assertIsNone(r["calorie_budget_change"])
        self.assertFalse(r["controlled_feeding_available"])

    def test_unreconciled_and_stale(self):
        self.daily["uncertain_events"] = 3
        self.weight["days_since_observation"] = 8
        r = advisory_status(self.options, self.daily, self.weight)
        self.assertIn("unreconciled_evidence", r["reasons"])
        self.assertIn("weight_stale", r["reasons"])

    def test_only_explicit_transport_calls_in_package(self):
        # Static regression guard, not a proof against every indirect call.
        for path in ROOT.glob("*.py"):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.assertNotEqual(node.func.attr, "call_service", str(path))
                    if node.func.attr == "async_call":
                        allowed = {"delivery.py": ("notify", "send_message"),
                                   "control_entry.py": ("button", "press")}
                        self.assertIn(path.name, allowed)
                        self.assertEqual(tuple(ast.literal_eval(a) for a in node.args[:2]),
                                         allowed[path.name])
