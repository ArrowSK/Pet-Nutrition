"""Synthetic native schedule and approval fixtures; no physical feeder."""
import importlib
import sys
import types
from pathlib import Path
from dataclasses import replace
import unittest

package = types.ModuleType("pet_nutrition_fallback_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + ".fallback")
f = importlib.import_module(package.__name__ + ".feeding")
NOW = "2026-01-02T12:00:00+00:00"


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"device_id": "synthetic", "timestamp": NOW,
            "mode": "Scheduled", "enabled": True, "timezone": "Europe/Budapest",
            "scheduled_limit": 100, "slots": [
                {"time": "08:00", "portions": 2, "repeat": "1,2,3,4,5,6,7", "enabled": True},
                {"time": "18:00", "portions": 1, "repeat": "1,2,3,4,5,6,7", "enabled": True}]}
        _, _, digest = m.canonical_schedule(self.snapshot)
        self.approval = m.FallbackApproval("synthetic", digest, 3, "Europe/Budapest",
            NOW, "2026-01-01T10:00:00+00:00", "synthetic offline test", True)
        self.plan = f.FeedingPlan("synthetic", "Europe/Budapest", digest, 3, 5, 2, 10, 50, 15, 30, 60)

    def verify(self, **changes):
        return m.verify_fallback({**self.snapshot, **changes}, self.approval, self.plan, NOW)

    def test_exact_approved_schedule(self):
        self.assertTrue(self.verify()["verified"])

    def test_reordered_slots_same_digest(self):
        self.assertTrue(self.verify(slots=list(reversed(self.snapshot["slots"])))["verified"])

    def test_shifted_time_same_total_blocks(self):
        rows = [dict(x) for x in self.snapshot["slots"]]
        rows[0]["time"] = "09:00"
        self.assertEqual(self.verify(slots=rows)["reason"], "schedule_changed")

    def test_changed_quantity_blocks(self):
        rows = [dict(x) for x in self.snapshot["slots"]]
        rows[0]["portions"] = 3
        self.assertEqual(self.verify(slots=rows)["reason"], "baseline_changed")

    def test_disabled_native_schedule_blocks(self):
        self.assertFalse(self.verify(enabled=False)["verified"])

    def test_smart_mode_blocks(self):
        self.assertFalse(self.verify(mode="Smart")["verified"])

    def test_stale_and_future_readback(self):
        for stamp in ("2026-01-02T11:00:00+00:00", "2026-01-02T12:01:00+00:00"):
            self.assertEqual(self.verify(timestamp=stamp)["reason"], "stale_or_future_evidence")

    def test_wrong_device(self):
        self.assertEqual(self.verify(device_id="other")["reason"], "device_mismatch")

    def test_timezone_drift(self):
        self.assertEqual(self.verify(timezone="UTC")["reason"], "timezone_changed")

    def test_bowl_limit_drift(self):
        self.assertEqual(self.verify(scheduled_limit=110)["reason"], "schedule_changed")

    def test_unknown_recurrence_duplicate_or_boolean(self):
        for changed in ({"repeat": "1,2"}, {"time": "18:00"}, {"portions": True}, {"enabled": "true"}):
            rows = [dict(x) for x in self.snapshot["slots"]]
            rows[0].update(changed)
            self.assertFalse(self.verify(slots=rows)["verified"])

    def test_approval_missing_or_inadequate(self):
        self.assertFalse(m.verify_fallback(self.snapshot, None, self.plan, NOW)["verified"])
        with self.assertRaises(ValueError):
            replace(self.approval, adequate=False)

    def test_plan_must_match(self):
        changed = replace(self.plan, baseline_portions=2)
        self.assertFalse(m.verify_fallback(self.snapshot, self.approval, changed, NOW)["verified"])
