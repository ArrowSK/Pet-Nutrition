"""Synthetic reporting, history correction and DST tests."""
import csv
import importlib
import io
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_reporting_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
Nutrition = importlib.import_module(package.__name__ + ".nutrition").Nutrition
WeightHistory = importlib.import_module(package.__name__ + ".weight").WeightHistory
reporting = importlib.import_module(package.__name__ + ".reporting")


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.n, self.w = Nutrition(), WeightHistory()
        self.n.add_profile(profile_id="wet", name="Test", food_type="wet", kcal_per_100g=80)
        self.n.log_meal(meal_id="m", profile_id="wet", grams=50,
                        timestamp="2026-03-29T22:30:00+00:00")

    def report(self, start="2026-03-29", end="2026-03-30", evidence=()):
        return list(reporting.daily_report(self.n, self.w, evidence, start, end, "Europe/Budapest"))

    def test_dst_local_dates_and_unknown(self):
        rows = self.report()
        self.assertIsNone(rows[0]["logged_kcal_subtotal"])
        self.assertEqual(rows[1]["logged_kcal_subtotal"], 40)
        self.assertIsNone(rows[1]["actual_total_kcal"])
        self.assertFalse(rows[1]["complete"])

    def test_year(self):
        self.assertEqual(len(self.report("2026-01-01", "2026-12-31")), 365)

    def test_range_validation(self):
        for start, end in (("2026-01-02", "2026-01-01"), ("2025-01-01", "2026-12-31")):
            with self.assertRaises(ValueError):
                self.report(start, end)

    def test_evidence_and_weight(self):
        stamp = "2026-03-29T22:30:00+00:00"
        self.w.record(observation_id="w", kg=5.7, timestamp=stamp)
        row = self.report(evidence=[{"timestamp": stamp, "kind": "consumed_reported", "grams": 10}])[1]
        self.assertEqual(row["reported_consumed_g"], 10)
        self.assertEqual(row["weight_median_kg"], 5.7)
        self.assertEqual(row["logged_kcal_subtotal"], 40)

    def test_correction_audit_and_roundtrip(self):
        correction = dict(correction_id="c", meal_id="m", grams=25, reason="Reweighed",
                          timestamp="2026-03-30T12:00:00+00:00")
        self.n.correct_meal(**correction)
        self.n.correct_meal(**correction)
        self.assertEqual(self.n.meals["m"]["grams"], 50)
        self.assertEqual(self.report()[1]["logged_kcal_subtotal"], 20)
        with self.assertRaises(ValueError):
            self.n.correct_meal(**{**correction, "grams": 30})
        self.assertEqual(Nutrition(self.n.snapshot()).snapshot(), self.n.snapshot())

    def test_migrate_old_snapshot(self):
        old = self.n.snapshot()
        old["schema"] = 1
        del old["corrections"]
        self.assertEqual(Nutrition(old).snapshot(), self.n.snapshot())

    def test_csv_unknown_blank(self):
        rows = list(csv.DictReader(io.StringIO(reporting.csv_report(
            self.n, self.w, [], "2026-03-29", "2026-03-30", "Europe/Budapest"))))
        self.assertEqual(rows[0]["logged_kcal_subtotal"], "")
        self.assertEqual(rows[1]["logged_kcal_subtotal"], "40.0")
        self.assertEqual(rows[1]["actual_total_kcal"], "")
