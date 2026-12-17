"""Reported meals are separate from validated readings and manual logs."""

from datetime import datetime, timezone
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("pn_intake")
pkg.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[pkg.__name__] = pkg
from pn_intake.intake import parse_event, summarise


class IntakeTests(unittest.TestCase):
    now = datetime(2026, 12, 14, tzinfo=timezone.utc)
    row = dict(
        type="EAT",
        event="Luna ate",
        secondSection="8g",
        firstSection="45s",
        id=17,
        createTime=int(now.timestamp() * 1000),
    )

    def test_explicit_units_and_identity(self):
        for change in (
            dict(type="FOOD_OUT"),
            dict(event="Max ate"),
            dict(petName="Max"),
            dict(secondSection="8"),
            dict(secondSection=None, total=8),
            dict(correctFlag=True),
            dict(id=None),
            dict(createTime=10**30),
            dict(createTime=self.row["createTime"] + 1),
        ):
            with self.subTest(change=change):
                self.assertIsNone(parse_event({**self.row, **change}, "Luna", self.now))

    def test_stable_replay(self):
        first = parse_event(self.row, "luna", self.now)
        self.assertEqual(first, parse_event(dict(self.row, id="17"), "Luna", self.now))
        self.assertEqual(first[1]["seconds"], 45)

    def test_no_double_count(self):
        daily = {"logged_kcal": {"dry": None, "wet": 20, "treat": 5}}
        self.assertIsNone(summarise([], 304, daily)["reported_g"])
        records = [parse_event(self.row, "Luna", self.now)[1]]
        self.assertEqual(
            summarise(records, 304, daily)["combined_estimate_kcal"], 49.32
        )
        daily["logged_kcal"]["dry"] = 24
        result = summarise(records, 304, daily)
        self.assertTrue(result["manual_dry_overlap"])
        self.assertIsNone(result["combined_estimate_kcal"])
        self.assertEqual(result["reported_dry_kcal"], 24.32)

    def test_explicit_oz(self):
        parsed = parse_event(dict(self.row, secondSection="0.07oz"), "Luna", self.now)
        self.assertAlmostEqual(parsed[1]["grams"], 1.98446661875)

    def test_consumption_counter_without_meal_count(self):
        daily = {"logged_kcal": {"dry": None, "wet": 10, "treat": None},
                 "device_reported_grams": {"consumed_reported": 5}}
        summary = summarise([], 300, daily)
        self.assertEqual(summary["combined_estimate_kcal"], 25)
        self.assertIsNone(summary["events"])
        self.assertIsNone(summary["last_event"])
        self.assertEqual(summary["intake_source"], "counter")
