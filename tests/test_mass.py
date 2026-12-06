"""Tests for pure mass normalization."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("mass", Path(__file__).parents[1] / "custom_components/pet_nutrition/mass.py")
mass = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mass)

class MassTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(mass.grams("10", "g"), 10)
        self.assertEqual(mass.grams("0.01", "kg"), 10)
        self.assertAlmostEqual(mass.grams(1, "oz"), 28.349523125)

    def test_invalid(self):
        for value in ("unknown", "unavailable", "nan", "inf", -1, None, True):
            with self.subTest(value=value):
                self.assertIsNone(mass.grams(value, "g"))
        self.assertIsNone(mass.grams(10, "portions"))

    def test_zero(self):
        self.assertEqual(mass.grams(0, "g"), 0)
