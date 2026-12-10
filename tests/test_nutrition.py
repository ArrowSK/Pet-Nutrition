"""Synthetic food accounting and missing-data tests."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_food_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
Nutrition = importlib.import_module(package.__name__ + ".nutrition").Nutrition


class NutritionTests(unittest.TestCase):
    def setUp(self):
        self.n = Nutrition()
        self.n.add_profile(profile_id="wet1", name="Wet A", food_type="wet", kcal_per_100g=80)
        self.n.add_profile(profile_id="dry1", name="Dry A", food_type="dry", kcal_per_100g=350)

    def meal(self, meal_id="m", profile_id="wet1", grams=50, stamp="2026-01-01T12:00:00+00:00"):
        self.n.log_meal(meal_id=meal_id, profile_id=profile_id, grams=grams, timestamp=stamp)

    def test_unknown_not_zero(self):
        result = self.n.daily("2026-01-01", "Europe/Budapest")
        self.assertIsNone(result["logged_kcal_subtotal"])
        self.assertIsNone(result["budget_kcal"])
        self.assertIsNone(result["actual_total_kcal"])

    def test_mixed_and_budget(self):
        self.meal()
        self.meal("d", "dry1", 10)
        self.n.set_budget("2026-01-01", 100)
        result = self.n.daily("2026-01-01", "Europe/Budapest")
        self.assertEqual(result["logged_kcal_subtotal"], 75)
        self.assertEqual(result["budget_less_logged_kcal"], 25)
        self.assertIsNone(result["actual_remaining_kcal"])
        self.assertFalse(result["complete"])

    def test_reported_not_double_counted(self):
        self.meal("d", "dry1", 10)
        result = self.n.daily("2026-01-01", "UTC", [
            {"kind": "consumed_reported", "grams": 10, "timestamp": "2026-01-01T12:00:00+00:00"}])
        self.assertEqual(result["logged_kcal_subtotal"], 35)
        self.assertEqual(result["device_reported_grams"]["consumed_reported"], 10)

    def test_immutable_profile_and_dedupe(self):
        self.meal()
        self.meal()
        with self.assertRaises(ValueError):
            self.meal(grams=60)
        with self.assertRaises(ValueError):
            self.n.add_profile(profile_id="wet1", name="Wet A", food_type="wet", kcal_per_100g=90)
        self.assertEqual(self.n.daily("2026-01-01", "UTC")["logged_kcal_subtotal"], 40)

    def test_local_day_and_roundtrip(self):
        self.meal(stamp="2026-01-01T23:30:00+00:00")
        copy = Nutrition(self.n.snapshot())
        self.assertEqual(copy.daily("2026-01-02", "Europe/Budapest")["logged_kcal_subtotal"], 40)
        self.assertIsNone(copy.daily("2026-01-01", "Europe/Budapest")["logged_kcal_subtotal"])

    def test_rolling_missing_days(self):
        self.meal()
        result = self.n.rolling_logged("2026-01-07", "UTC", 7)
        self.assertEqual(result["days_with_logs"], 1)
        self.assertEqual(result["logged_day_average_kcal"], 40)
        self.assertIsNone(result["actual_intake_average_kcal"])

    def test_invalid_inputs(self):
        for grams in (-1, float("nan"), True):
            with self.assertRaises(ValueError):
                self.meal(grams=grams)
        with self.assertRaises(ValueError):
            self.meal(profile_id="missing")
        with self.assertRaises(ValueError):
            self.n.set_budget("2026-01-01", -1)
        self.n.set_budget("2026-01-01", 100)
        self.n.set_budget("2026-01-01", None)
        self.assertIsNone(self.n.daily("2026-01-01", "UTC")["budget_kcal"])
