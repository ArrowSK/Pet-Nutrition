"""Synthetic only; no HA, cloud, or real feeder."""
import asyncio
from dataclasses import replace
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_feeding_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + ".feeding")
NOW = "2026-01-01T12:00:00+00:00"
PLAN = m.FeedingPlan("synthetic", "Europe/Budapest", "schedule-a", 3, 5, 2, 10, 50, 15, 30, 60)
EVIDENCE = m.FeedingEvidence(NOW, "2026-01-01", "schedule-a", True, True, True, True, True, True, 5, 0, 0)


class PolicyTests(unittest.TestCase):
    def test_baseline_reserved(self):
        self.assertEqual(m.decision(PLAN, EVIDENCE, {}, NOW, armed=True)["portions"], 2)

    def test_default_off(self):
        self.assertEqual(m.decision(PLAN, EVIDENCE, {}, NOW, armed=False)["portions"], 0)

    def test_failed_prerequisites(self):
        for key in ("native_enabled", "offline_fallback_verified", "baseline_adequacy_approved",
                    "supervision_completed", "accounting_complete", "feeder_healthy"):
            self.assertEqual(m.decision(PLAN, replace(EVIDENCE, **{key: False}), {}, NOW, armed=True)["portions"], 0)

    def test_schedule_drift_and_stale(self):
        for ev in (replace(EVIDENCE, native_schedule_fingerprint="other"),
                   replace(EVIDENCE, timestamp="2026-01-01T11:00:00+00:00")):
            self.assertEqual(m.decision(PLAN, ev, {}, NOW, armed=True)["portions"], 0)

    def test_external_food_reserved(self):
        ev = replace(EVIDENCE, external_extra_portions_upper=1, external_extra_grams_upper=10)
        self.assertEqual(m.decision(PLAN, ev, {}, NOW, armed=True)["portions"], 1)

    def test_no_refill_above_threshold(self):
        self.assertEqual(m.decision(PLAN, replace(EVIDENCE, bowl_g=15), {}, NOW, armed=True)["portions"], 0)

    def test_portion_mass_ceiling(self):
        with self.assertRaises(ValueError):
            replace(PLAN, portion_upper_g=11)


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.saved, self.calls = [], []
        async def save(data):
            self.saved.append(data)
        async def dispense(portions):
            self.assertEqual(self.saved[-1]["records"]["slot"]["status"], "reserved")
            self.calls.append(portions)
            return True
        self.c = m.FeedingController(save=save, dispense=dispense)

    async def attempt(self, key="slot"):
        return await self.c.attempt(request_id=key, plan=PLAN, evidence=EVIDENCE, now=NOW, armed=True)

    async def test_reserve_before_dispatch_and_dedupe(self):
        self.assertEqual((await self.attempt())["status"], "acknowledged")
        await self.attempt()
        self.assertEqual(self.calls, [2])
        self.assertEqual((await self.attempt("another"))["reason"], "unresolved_command")

    async def test_restart_unknown_blocks_even_next_day(self):
        await self.attempt()
        self.c = m.FeedingController(save=self.c.save, dispense=self.c.dispense, snapshot=self.saved[-1])
        tomorrow = "2026-01-02T12:00:00+00:00"
        result = await self.c.attempt(request_id="next", plan=PLAN,
            evidence=replace(EVIDENCE, timestamp=tomorrow, day="2026-01-02"), now=tomorrow, armed=True)
        self.assertEqual(result["reason"], "unresolved_command")

    async def test_reconciled_attempt_still_counts(self):
        await self.attempt()
        await self.c.reconcile("slot", physically_confirmed=False, evidence_note="Synthetic evidence", timestamp=NOW)
        self.assertEqual((await self.attempt("another"))["portions"], 0)

    async def test_save_failure_never_dispatches(self):
        async def broken(data):
            raise OSError("Synthetic storage failure")
        self.c.save = broken
        with self.assertRaises(OSError):
            await self.attempt()
        self.assertEqual(self.calls, [])

    async def test_ambiguous_dispatch_not_retried(self):
        async def ambiguous(portions):
            self.calls.append(portions)
            raise TimeoutError()
        self.c.dispense = ambiguous
        self.assertEqual((await self.attempt())["status"], "unknown")
        await self.attempt()
        self.assertEqual(self.calls, [2])
