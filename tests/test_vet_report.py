"""Cross-check local dates, optional inputs and the calorie denominator."""

import sys
import types
from pathlib import Path
import unittest

pkg = types.ModuleType("pn_vet")
pkg.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[pkg.__name__] = pkg
from pn_vet.nutrition import Nutrition
from pn_vet.weight import WeightHistory
from pn_vet.vet_report import build_report


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.n = Nutrition()
        self.w = WeightHistory()
        self.events = {"2026-02-01": {"a": {"grams": 10}}}
        self.stamp = "2026-01-31T23:15:00+00:00"

    def report(self, end="2026-02-02"):
        return build_report(
            self.n, self.w, self.events, 304, "Europe/Budapest", "2026-01-31", end
        )

    def test_corrected_food_and_weight(self):
        self.n.add_profile(
            profile_id="w", name="Wet & fish", food_type="wet", kcal_per_100g=80
        )
        self.n.log_meal(meal_id="m", profile_id="w", timestamp=self.stamp, grams=85)
        self.n.correct_meal(
            correction_id="1",
            meal_id="m",
            timestamp=self.stamp,
            grams=50,
            reason="leftovers",
        )
        for i in [5, 6]:
            self.w.record(observation_id=str(i), kg=i, timestamp=self.stamp)
        before, day, after = self.report()["rows"]
        self.assertEqual(day["weight"], 5.5)
        self.assertIn("Wet & fish", day["foods"])
        self.assertEqual(day["estimate"], 70.4)
        self.assertEqual(day["wet"], 50)
        self.assertIsNone(before["estimate"])
        self.assertIsNone(after["feeder"])

    def test_overlap(self):
        self.n.add_profile(
            profile_id="d", name="Dry", food_type="dry", kcal_per_100g=350
        )
        self.n.log_meal(meal_id="m", profile_id="d", timestamp=self.stamp, grams=15)
        day = self.report()["rows"][1]
        self.assertTrue(day["overlap"])
        self.assertIsNone(day["estimate"])
        self.assertEqual(day["feeder"], 10)
        self.assertEqual(day["dry"], 15)

    def test_range(self):
        self.assertEqual(len(self.report("2027-01-30")["rows"]), 365)
        for end in ("2027-06-01", "2026-01-30"):
            with self.assertRaises(ValueError):
                self.report(end)
