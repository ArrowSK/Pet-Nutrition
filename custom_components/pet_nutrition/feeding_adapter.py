"""Atomic explicit-portion adapter contract, not registered with HA.

The transport is injected. Only a dedicated atomic CATLINK action is accepted;
the legacy number + button sequence is deliberately unsupported.
"""
from dataclasses import dataclass
import asyncio


@dataclass(frozen=True)
class AtomicBinding:
    device_id: str
    domain: str = "catlink"
    service: str = "fresh2_dispense_portions"

    def __post_init__(self):
        if not isinstance(self.device_id, str) or not self.device_id.strip():
            raise ValueError("Explicit device binding required")
        if (self.domain, self.service) != ("catlink", "fresh2_dispense_portions"):
            raise ValueError("Only the dedicated atomic action is supported")


class AtomicDispensingAdapter:
    """One explicit action per invocation, no retry and no optimistic delivery.

    invoke must implement a blocking response-capable action. It must return
    exactly the acknowledgment contract below, never a physical delivery claim.
    The future runtime must supply a verified binding and shared ownership lock.
    """
    def __init__(self, binding, *, available, invoke, timeout_seconds, ownership_lock):
        if not isinstance(binding, AtomicBinding):
            raise ValueError("Invalid binding")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
            raise ValueError("Explicit bounded timeout required")
        self.binding = binding
        self.available = available
        self.invoke = invoke
        self.timeout_seconds = timeout_seconds
        self.lock = ownership_lock

    async def __call__(self, portions):
        if type(portions) is not int or not 1 <= portions <= 5:
            raise ValueError("Expected 1–5 whole portions")
        async with self.lock:
            if self.available(self.binding.domain, self.binding.service) is not True:
                return False
            try:
                async with asyncio.timeout(self.timeout_seconds):
                    result = await self.invoke(
                        self.binding.domain, self.binding.service,
                        {"device_id": self.binding.device_id, "portions": portions})
            except asyncio.CancelledError:
                raise
            except Exception:
                return False
            return (isinstance(result, dict)
                    and result.get("status") == "acknowledged"
                    and type(result.get("portions")) is int
                    and result["portions"] == portions
                    and result.get("device_id") == self.binding.device_id)
