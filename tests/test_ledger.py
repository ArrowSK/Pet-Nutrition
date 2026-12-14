"""Synthetic evidence and reconciliation tests; no live HA."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_test_core")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
Ledger = importlib.import_module(package.__name__ + ".ledger").Ledger
Reconciler = importlib.import_module(package.__name__ + ".reconciliation").Reconciler


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger()
        self.rec = Reconciler(self.ledger)

    def sample(self, role, value, minute, source=None):
        return self.rec.observe(role, source or role, value,
                                f"2026-01-01T12:{minute:02d}:00+00:00")

    def test_bowl_is_not_ingestion(self):
        self.sample("bowl", 50, 0)
        self.sample("bowl", 49, 1)
        self.sample("bowl", 40, 2)
        self.sample("bowl", 0, 3)
        self.assertEqual([e["kind"] for e in self.ledger.events],
                         ["baseline", "baseline", "unreconciled", "unreconciled"])

    def test_counter_and_bowl_not_double_counted(self):
        self.rec = Reconciler(self.ledger, consumed_source="consumed")
        self.sample("consumed", 20, 0)
        self.sample("bowl", 50, 0)
        self.sample("consumed", 30, 1)
        self.sample("bowl", 40, 1)
        events = [e for e in self.ledger.events if e["kind"].startswith("consumed")]
        self.assertEqual([(e["kind"], e["grams"]) for e in events],
                         [("consumed_reported", 10)])

    def test_duplicate_and_out_of_order(self):
        self.sample("dispensed", 10, 0)
        self.sample("dispensed", 20, 2)
        self.assertFalse(self.sample("dispensed", 20, 2))
        self.assertFalse(self.sample("dispensed", 15, 1))
        self.assertEqual(len(self.ledger.events), 2)

    def test_reset_and_missing(self):
        self.sample("consumed", 100, 0)
        self.sample("consumed", 0, 1)
        self.sample("consumed", None, 2)
        self.sample("consumed", 7, 3)
        self.assertEqual([e["kind"] for e in self.ledger.events],
                         ["baseline", "reset", "gap", "baseline"])

    def test_sparse_counter_and_source_change(self):
        self.sample("dispensed", 10, 0)
        self.sample("dispensed", 30, 30)
        self.sample("dispensed", 100, 31, "other")
        self.assertEqual([e["kind"] for e in self.ledger.events],
                         ["baseline", "dispensed_reported", "baseline"])

    def test_roundtrip(self):
        self.sample("bowl", 40, 0)
        self.sample("bowl", 30, 1)
        restored = Ledger(self.ledger.snapshot())
        self.assertEqual(restored.snapshot(), self.ledger.snapshot())
        self.assertFalse(Reconciler(restored).observe(
            "bowl", "bowl", 30, "2026-01-01T12:01:00+00:00"))

    def test_invalid_and_conflicting_records(self):
        args = dict(key="a", kind="wet", timestamp="2026-01-01T00:00:00+00:00",
                    source="manual", grams=10)
        self.assertTrue(self.ledger.append(**args))
        self.assertFalse(self.ledger.append(**args))
        with self.assertRaises(ValueError):
            self.ledger.append(**{**args, "grams": 11})
        for mass in (float("nan"), -1, True, None):
            with self.subTest(mass=mass), self.assertRaises(ValueError):
                self.ledger.append(**{**args, "key": "b", "grams": mass})

    def test_unknown_schema(self):
        with self.assertRaises(ValueError):
            Ledger({"schema": 99, "events": [], "baselines": {}})
