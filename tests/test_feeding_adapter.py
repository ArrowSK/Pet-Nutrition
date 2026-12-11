"""Synthetic transport; never connects to HA or CATLINK."""
import asyncio
import importlib
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType("pet_nutrition_adapter_test")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/pet_nutrition")]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + ".feeding_adapter")


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.binding = m.AtomicBinding("synthetic-device","test_feeder","dispense")
        self.response = {"device_id": "synthetic-device", "portions": 2,
                         "status": "acknowledged"}
        async def invoke(domain, service, data):
            self.calls.append((domain, service, data))
            return self.response
        self.adapter = m.AtomicDispensingAdapter(
            self.binding, available=lambda *args: True, invoke=invoke,
            timeout_seconds=1, ownership_lock=asyncio.Lock())

    async def test_exact_atomic_payload(self):
        self.assertTrue(await self.adapter(2))
        self.assertEqual(self.calls, [("test_feeder", "dispense",
                                      {"device_id": "synthetic-device", "portions": 2})])

    async def test_unavailable_never_calls(self):
        self.adapter.available = lambda *args: False
        self.assertFalse(await self.adapter(2))
        self.assertEqual(self.calls, [])

    async def test_invalid_portions_never_calls(self):
        for value in (True, 0, 6, 1.5, "2"):
            with self.assertRaises(ValueError):
                await self.adapter(value)
        self.assertEqual(self.calls, [])

    async def test_wrong_acknowledgment(self):
        for response in (None, False, {"status": "confirmed"},
                         {**self.response, "device_id": "other"},
                         {**self.response, "portions": 3}):
            self.response = response
            self.assertFalse(await self.adapter(2))
        self.assertEqual(len(self.calls), 5)

    async def test_transport_error_no_retry(self):
        async def broken(*args):
            self.calls.append(args)
            raise TimeoutError()
        self.adapter.invoke = broken
        self.assertFalse(await self.adapter(2))
        self.assertEqual(len(self.calls), 1)

    async def test_timeout_no_retry(self):
        async def slow(*args):
            self.calls.append(args)
            await asyncio.sleep(10)
        self.adapter.invoke = slow
        self.assertFalse(await self.adapter(2))
        self.assertEqual(len(self.calls), 1)

    async def test_cancel_propagates(self):
        async def cancelled(*args):
            raise asyncio.CancelledError()
        self.adapter.invoke = cancelled
        with self.assertRaises(asyncio.CancelledError):
            await self.adapter(2)

    def test_legacy_or_arbitrary_action_rejected(self):
        with self.assertRaises(ValueError):
            m.AtomicBinding("synthetic-device", domain="button", service="press")


    async def test_fixed_button(self):
        self.adapter.binding=m.AtomicBinding("synthetic-device","button","press",
            target_field="entity_id",target_value="button.synthetic_feed",fixed_portions=1)
        self.response=True
        self.assertTrue(await self.adapter(1))
        self.assertEqual(self.calls,[("button","press",{"entity_id":"button.synthetic_feed"})])
        with self.assertRaises(ValueError):
            await self.adapter(2)
        self.assertEqual(len(self.calls),1)
