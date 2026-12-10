"""Cross-module synthetic regressions for restart, data ordering and invariants."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_release_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
load = lambda name: importlib.import_module(package.__name__ + "." + name)
Ledger = load("ledger").Ledger
Reconciler = load("reconciliation").Reconciler
Nutrition = load("nutrition").Nutrition
WeightHistory = load("weight").WeightHistory
reporting = load("reporting")
advisory = load("advisory")


class ReleaseRegressions(unittest.TestCase):
    def test_out_of_order_after_gap_and_restart(self):
        ledger = Ledger()
        rec = Reconciler(ledger)
        rec.observe("consumed", "sensor.total", 10, "2026-01-01T10:00:00+00:00")
        rec.observe("consumed", "sensor.total", None, "2026-01-01T10:02:00+00:00")
        restored = Ledger(ledger.snapshot())
        self.assertFalse(Reconciler(restored).observe(
            "consumed", "sensor.total", 15, "2026-01-01T10:01:00+00:00"))
        self.assertNotIn("consumed", restored.baselines)

    def test_no_quantities_across_restart(self):
        ledger = Ledger()
        Reconciler(ledger).observe("dispensed", "sensor.total", 10, "2026-01-01T10:00:00+00:00")
        restored = Ledger(ledger.snapshot())
        restored.baselines.clear()
        Reconciler(restored).observe("dispensed", "sensor.total", 50, "2026-01-01T10:03:00+00:00")
        self.assertFalse(any(e["kind"] == "dispensed_reported" for e in restored.events))

    def test_old_schema_without_watermarks(self):
        ledger = Ledger({"schema": 1, "events": [], "baselines": {}})
        self.assertEqual(ledger.watermarks, {})

    def test_year_report_does_not_invent_intake(self):
        nutrition, weight, ledger = Nutrition(), WeightHistory(), Ledger()
        for i in range(60):
            Reconciler(ledger).observe("bowl", "sensor.bowl", 50-i%5,
                                       f"2026-01-01T12:{i:02d}:00+00:00")
        rows = list(reporting.daily_report(nutrition, weight, ledger.events,
                                           "2026-01-01", "2026-12-31", "Europe/Budapest"))
        self.assertEqual(len(rows), 365)
        self.assertTrue(all(r["actual_total_kcal"] is None and not r["complete"] for r in rows))
        self.assertTrue(all(r["logged_kcal_subtotal"] is None for r in rows))

    def test_observation_and_advisory_never_prescribe(self):
        for mode in ("observation", "advisory", "controlled", None):
            result = advisory.advisory_status({"operating_mode": mode},
                                               {"complete": True, "budget_kcal": 180},
                                               {"rapid_loss_flag": False, "days_since_observation": 0})
            self.assertIsNone(result["feeding_quantity_g"])
            self.assertIsNone(result["calorie_budget_change"])
            self.assertFalse(result["controlled_feeding_available"])
