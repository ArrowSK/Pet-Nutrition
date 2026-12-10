"""Synthetic weight history, target and trend tests."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_weight_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
WeightHistory = importlib.import_module(package.__name__ + ".weight").WeightHistory


class WeightTests(unittest.TestCase):
    def setUp(self):
        self.w = WeightHistory()

    def add(self, day, kg, identifier=None, hour=12):
        return self.w.record(observation_id=identifier or str(day), kg=kg,
                             timestamp=f"2026-01-{day:02d}T{hour:02d}:00:00+00:00")

    def summary(self, day=21):
        return self.w.summary(f"2026-01-{day:02d}T23:00:00+00:00", "UTC")

    def test_unknown_defaults(self):
        result = self.summary()
        for key in ("current_kg", "target_kg", "progress_pct", "rapid_loss_flag", "linear_target_date"):
            self.assertIsNone(result[key])

    def test_record_idempotent(self):
        self.assertTrue(self.add(1, 5.7))
        self.assertFalse(self.add(1, 5.7))
        with self.assertRaises(ValueError):
            self.add(1, 5.8)
        self.assertEqual(self.summary()["observation_count"], 1)

    def test_progress(self):
        self.w.set_target(5)
        self.add(1, 6)
        self.add(21, 5.5)
        self.assertAlmostEqual(self.summary()["progress_pct"], 50)
        self.assertAlmostEqual(self.summary()["remaining_kg"], .5)

    def test_trend_and_threshold(self):
        for d in (1, 8, 15, 18, 21):
            self.add(d, 6 - .01*(d-1))
        self.w.set_target(5)
        self.w.set_loss_limit(0.5)
        r = self.summary()
        self.assertAlmostEqual(r["trend_7d"]["kg_week"], -.07)
        self.assertAlmostEqual(r["trend_30d"]["kg_week"], -.07)
        self.assertTrue(r["rapid_loss_flag"])
        self.assertIsNone(r["linear_target_date"])
        self.w.set_loss_limit(5)
        self.assertFalse(self.summary()["rapid_loss_flag"])
        self.assertIsNotNone(self.summary()["linear_target_date"])

    def test_sparse_and_stale(self):
        self.add(1, 6)
        self.add(2, 5)
        self.w.set_target(4)
        self.w.set_loss_limit(1)
        self.assertIsNone(self.summary()["trend_30d"]["kg_week"])
        self.assertIsNone(self.summary()["rapid_loss_flag"])

    def test_daily_median(self):
        self.add(15, 6)
        self.add(15, 7, "extra", 13)
        self.add(15, 5, "extra2", 14)
        self.add(18, 5.7)
        self.add(21, 5.4)
        r = self.summary()
        self.assertEqual(r["trend_7d"]["days"], 3)
        self.assertAlmostEqual(r["trend_7d"]["kg_week"], -.7)

    def test_future_excluded(self):
        self.add(1, 6)
        self.add(21, 5)
        self.assertEqual(self.summary(10)["current_kg"], 6)

    def test_validation_roundtrip(self):
        for value in (0, -1, True, float("nan")):
            with self.assertRaises(ValueError):
                self.add(1, value)
        self.add(1, 5.7)
        self.w.set_target(4.9)
        self.w.set_loss_limit(1)
        self.assertEqual(WeightHistory(self.w.snapshot()).snapshot(), self.w.snapshot())
        self.w.set_loss_limit(None)
        self.assertIsNone(self.summary()["loss_limit_pct_week"])

    def test_gain_not_predicted(self):
        for d in (1, 8, 15, 18, 21):
            self.add(d, 5 + .01*d)
        self.w.set_target(4)
        self.assertIsNone(self.summary()["linear_target_date"])
        self.assertLess(self.summary()["progress_pct"], 0)
