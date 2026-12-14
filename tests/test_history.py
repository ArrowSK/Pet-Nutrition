"""Reproduce sparse counters and local day boundaries, including DST."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys
import types
import unittest

pkg = types.ModuleType("pn_history")
pkg.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[pkg.__name__] = pkg
from pn_history.history import History, RAW_LIMIT
from pn_history.ledger import Ledger
from pn_history.local_accounting import LocalAccounting
from pn_history.nutrition import Nutrition
from pn_history.reconciliation import Reconciler
from pn_history.reporting import daily_report
from pn_history.weight import WeightHistory

TZ = "Europe/Budapest"


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger()
        self.rec = Reconciler(self.ledger, timezone=TZ)
        self.local = LocalAccounting(
            source_id="test", timezone=TZ, max_gap_seconds=900, noise_g=2
        )

    def counter(self, stamp, value):
        self.rec.observe("dispensed", "sensor.total", value, stamp)
        self.local.observe("dispensed", value, stamp)

    def test_sparse_counter(self):
        self.counter("2026-03-29T00:15:00+01:00", 100)
        self.counter("2026-03-29T04:15:00+02:00", 110)
        self.assertEqual(self.local.summary("2026-03-29")["dispensed_reported_g"], 10)
        self.assertEqual(self.ledger.events[-1]["kind"], "dispensed_reported")
        self.counter("2026-03-29T04:16:00+02:00", None)
        self.counter("2026-03-29T05:16:00+02:00", 130)
        self.assertEqual(self.ledger.events[-1]["kind"], "baseline")

    def test_midnight(self):
        self.counter("2026-12-13T23:58:00+01:00", 100)
        self.counter("2026-12-14T00:03:00+01:00", 110)
        rows = list(
            daily_report(
                Nutrition(),
                WeightHistory(),
                self.ledger.events,
                "2026-12-13",
                "2026-12-14",
                TZ,
            )
        )
        self.assertTrue(all(r["reported_dispensed_g"] is None for r in rows))
        self.assertEqual(rows[1]["unallocated_dispensed_g"], 10)
        self.assertEqual(
            self.local.summary("2026-12-14")["unallocated_dispensed_g"], 10
        )

    def test_year(self):
        history = History(TZ)
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        for i in range(365 * 288):
            stamp = (start + timedelta(minutes=i * 5)).isoformat()
            self.rec.observe("dispensed", "sensor.test", i, stamp)
            history.compact(self.ledger)
        self.assertLessEqual(len(self.ledger.events), RAW_LIMIT)
        self.assertEqual(len(self.ledger.events), len(self.ledger.keys))
        state = json.dumps([history.snapshot(), self.ledger.snapshot()])
        self.assertLess(len(state), 200000)
        days, raw = json.loads(state)
        restored = History(TZ, days)
        result = list(
            daily_report(
                Nutrition(),
                WeightHistory(),
                restored.evidence(Ledger(raw)),
                "2025-01-01",
                "2026-01-01",
                TZ,
            )
        )
        self.assertEqual(sum(r["evidence_samples"] for r in result), 365 * 288)
        self.assertEqual(
            sum(
                (r["reported_dispensed_g"] or 0) + (r["unallocated_dispensed_g"] or 0)
                for r in result
            ),
            365 * 288 - 1,
        )
        self.assertEqual(sum(r["uncertain_events"] for r in result), 365)
        with self.assertRaises(ValueError):
            History("UTC", days)
