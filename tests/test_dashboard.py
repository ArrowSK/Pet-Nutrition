"""Offline dashboard contract tests using synthetic registry identities."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location(
    "dashboard", ROOT / "custom_components/pet_nutrition/dashboard.py")
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.mapping = {k: f"{v}.renamed_{i}" for i, (k,v) in enumerate(dashboard.REQUIRED.items())}
        self.rows = [{"entity_id": v, "unique_id": f"entry_{k}",
                      "platform": "pet_nutrition", "config_entry_id": "entry",
                      "disabled_by": None} for k,v in self.mapping.items()]

    def test_registry_identity_not_name(self):
        self.assertEqual(dashboard.resolve_entities(self.rows, "entry"), self.mapping)

    def test_other_pet_ignored(self):
        rows = self.rows + [{**self.rows[0], "config_entry_id": "another",
                             "entity_id": "sensor.other_pet"}]
        self.assertEqual(dashboard.resolve_entities(rows, "entry"), self.mapping)

    def test_missing_or_disabled_fails(self):
        with self.assertRaises(ValueError):
            dashboard.resolve_entities(self.rows[1:], "entry")
        with self.assertRaises(ValueError):
            dashboard.resolve_entities([{**self.rows[0], "disabled_by": "user"}] + self.rows[1:], "entry")

    def test_duplicate_identity_fails(self):
        with self.assertRaises(ValueError):
            dashboard.resolve_entities(self.rows + [self.rows[0]], "entry")

    def test_invalid_domain_and_duplicate_mapping(self):
        for value in ("switch.feeder", "sensor.invalid-id", self.mapping["nutrition_dry"]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                dashboard.build_dashboard({**self.mapping, "bowl_entity": value})

    def test_five_views_and_subview(self):
        views = dashboard.build_dashboard(self.mapping)["views"]
        self.assertEqual([v["path"] for v in views if not v.get("subview")],
                         ["overview", "nutrition", "weight", "health", "settings"])
        self.assertEqual([v["path"] for v in views if v.get("subview")], ["logging"])
        self.assertTrue(all(v["type"] == "sections" for v in views))

    def test_references_and_no_actuator_actions(self):
        config = dashboard.build_dashboard(self.mapping)
        paths = {v["path"] for v in config["views"]}
        def walk(node):
            if isinstance(node, dict):
                if "entity" in node:
                    self.assertIn(node["entity"], self.mapping.values())
                if "action" in node:
                    self.assertIn(node["action"], {"navigate", "more-info"})
                if "navigation_path" in node:
                    self.assertIn(node["navigation_path"], paths)
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    if isinstance(value, str) and "." in value:
                        self.assertIn(value, self.mapping.values())
                    else:
                        walk(value)
        walk(config)

    def test_optional_counter(self):
        config = dashboard.build_dashboard({**self.mapping,
            "consumed_total_entity": "sensor.extra_counter"})
        self.assertIn("sensor.extra_counter", str(config))
