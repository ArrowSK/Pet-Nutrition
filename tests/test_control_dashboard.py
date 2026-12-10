"""Offline preview and draft validation; synthetic data only."""
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_control_dashboard_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
d = importlib.import_module(package.__name__ + ".dashboard")
c = importlib.import_module(package.__name__ + ".control_dashboard")
f = importlib.import_module(package.__name__ + ".feeding")
v = importlib.import_module(package.__name__ + ".fallback")


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.mapping = {k: f"{domain}.synthetic_{i}" for i,(k,domain) in enumerate(d.REQUIRED.items())}

    def test_existing_dashboard_preserved(self):
        original = d.build_dashboard(self.mapping)
        preview = d.build_dashboard(self.mapping, include_control_preview=True)
        self.assertEqual(preview["views"][:len(original["views"])], original["views"])
        self.assertEqual([x["path"] for x in preview["views"][-3:]],
                         ["controlled-feeding", "feeding-setup", "feeding-safety"])

    def test_no_actuator_actions_or_fake_entities(self):
        preview = d.build_dashboard(self.mapping, include_control_preview=True)
        paths = {v["path"] for v in preview["views"]}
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
                    walk(value)
        walk(preview)

    def test_unknown_not_zero(self):
        summary = c.control_summary()
        self.assertIsNone(summary["baseline_portions"])
        self.assertIsNone(summary["remaining_supplemental_portions"])
        self.assertFalse(summary["armed"])
        self.assertFalse(summary["runtime_available"])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        digest = "a"*64
        self.plan = f.FeedingPlan("synthetic", "Europe/Budapest", digest, 3, 5, 1, 10, 50, 15, 30, 60)
        self.approval = v.FallbackApproval("synthetic", digest, 3, "Europe/Budapest",
            "2026-01-02T12:00:00+00:00", "2026-01-01T12:00:00+00:00", "synthetic", True)
        self.args = dict(device_id="synthetic", evaluation_interval_seconds=300,
            native_guard_seconds=120, notification_channels=["local"], reminder_seconds=600)

    def test_draft_never_arms(self):
        data = c.draft_settings(self.plan, self.approval, **self.args)
        self.assertFalse(data["armed"])
        self.assertFalse(data["runtime_available"])
        self.assertEqual(data["plan"]["baseline_portions"], 3)

    def test_wrong_device_rejected(self):
        with self.assertRaises(ValueError):
            c.draft_settings(self.plan, self.approval, **{**self.args, "device_id":"other"})

    def test_invalid_channels_and_times(self):
        for changes in ({"notification_channels":["unknown"]}, {"notification_channels":["local","local"]},
                        {"evaluation_interval_seconds":True}, {"native_guard_seconds":43200}):
            with self.assertRaises(ValueError):
                c.draft_settings(self.plan,self.approval,**{**self.args,**changes})
