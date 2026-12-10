"""Synthetic monitoring and deduplication tests."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_alert_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
alerts = importlib.import_module(package.__name__ + ".alerts")
NOW = "2026-01-01T12:00:00+00:00"


class AlertTests(unittest.TestCase):
    def evaluate(self, **changes):
        args = dict(options={}, now=NOW, bowl={"grams": 0, "timestamp": NOW},
                    daily={"complete": False}, weight={"days_since_observation": 1,
                    "rapid_loss_flag": False}, storage_healthy=True)
        return alerts.assess(**{**args, **changes})

    def test_zero_bowl_not_appetite_alert(self):
        r = self.evaluate()
        self.assertEqual(r["alerts"], {})
        self.assertEqual(r["appetite_status"], "unknown")
        self.assertFalse(r["intake_complete"])

    def test_missing_and_stale(self):
        self.assertIn("bowl_missing", self.evaluate(bowl=None)["alerts"])
        r = self.evaluate(bowl={"grams": 10, "timestamp": "2026-01-01T11:00:00+00:00"})
        self.assertIn("bowl_stale", r["alerts"])

    def test_threshold_distinct_from_missing(self):
        r = self.evaluate(weight={"days_since_observation": 1, "rapid_loss_flag": True})
        self.assertEqual(r["alerts"]["weight_threshold"]["category"], "threshold")
        r = self.evaluate(weight={})
        self.assertNotIn("weight_threshold", r["alerts"])
        self.assertIn("weight_stale", r["alerts"])

    def test_storage_and_evidence(self):
        r = self.evaluate(storage_healthy=False, daily={"uncertain_events": 3})
        self.assertIn("storage", r["alerts"])
        self.assertIn("unreconciled", r["alerts"])
        self.assertFalse(r["feeding_control"])

    def test_opt_in_and_bad_settings(self):
        self.assertFalse(alerts.settings({})["notifications"])
        self.assertFalse(alerts.settings({"notifications": "true"})["notifications"])
        self.assertTrue(alerts.settings({"notifications": True})["notifications"])
        self.assertEqual(alerts.settings({"cooldown_minutes": -1})["cooldown_minutes"], 60)

    def test_restart_dedupe(self):
        journal = alerts.AlertJournal()
        self.assertEqual(journal.due({"a": {}}, NOW, 60), ["a"])
        journal.mark("a", NOW)
        restored = alerts.AlertJournal(journal.snapshot())
        self.assertEqual(restored.due({"a": {}, "b": {}}, NOW, 60), ["b"])
        self.assertEqual(restored.due({"a": {}}, "2026-01-01T13:00:00+00:00", 60), ["a"])

    def test_custom_threshold(self):
        r = self.evaluate(options={"bowl_stale_minutes": 90},
                          bowl={"grams": 10, "timestamp": "2026-01-01T11:00:00+00:00"})
        self.assertNotIn("bowl_stale", r["alerts"])
