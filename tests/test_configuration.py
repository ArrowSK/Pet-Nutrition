"""Regression tests for configuration migration and source identity."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "configuration", Path(__file__).parents[1] / "custom_components/pet_nutrition/configuration.py"
)
configuration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(configuration)


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.data = {"bowl_entity": "sensor.bowl", "initial_weight": 5.7,
                     "target_weight": 4.9, "dry_energy_density": 350}

    def test_migration(self):
        original = {"operating_mode": "controlled", "other": 1}
        self.assertEqual(configuration.migrate_options(original),
                         {"operating_mode": "observation", "other": 1})
        self.assertEqual(original["operating_mode"], "controlled")

    def test_add_counter_preserves_data(self):
        result = configuration.apply_sources(
            self.data, {"bowl_entity": "sensor.bowl", "consumed_total_entity": "sensor.total"}
        )
        self.assertEqual(result, {**self.data, "consumed_total_entity": "sensor.total"})
        self.assertNotIn("consumed_total_entity", self.data)

    def test_duplicate_sources(self):
        self.assertEqual(configuration.source_errors(
            self.data, {"bowl_entity": "sensor.bowl", "consumed_total_entity": "sensor.bowl"}
        )["base"], "duplicate_sources")

    def test_existing_bowl_cannot_change(self):
        with self.assertRaises(ValueError):
            configuration.apply_sources(self.data, {"bowl_entity": "sensor.other"})

    def test_existing_counter_cannot_change_or_be_removed(self):
        data = {**self.data, "consumed_total_entity": "sensor.total"}
        for new in ("sensor.other", None):
            with self.subTest(new=new), self.assertRaises(ValueError):
                configuration.apply_sources(data, {**data, "consumed_total_entity": new})
