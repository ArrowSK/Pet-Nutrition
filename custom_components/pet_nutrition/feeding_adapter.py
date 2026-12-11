"""Manufacturer-independent, explicitly bound HA feeding actions."""
from dataclasses import dataclass
import asyncio
import re

TOKEN = re.compile(r"^[a-z0-9_]+$")
ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")

@dataclass(frozen=True)
class AtomicBinding:
    device_id: str
    domain: str
    service: str
    target_field: str = "device_id"
    target_value: str | None = None
    portions_field: str = "portions"
    fixed_portions: int | None = None

    def __post_init__(self):
        if not isinstance(self.device_id,str) or not self.device_id.strip():
            raise ValueError("Explicit feeder identity required")
        if not all(isinstance(v,str) and TOKEN.fullmatch(v) for v in
                   (self.domain,self.service,self.target_field,self.portions_field)):
            raise ValueError("Invalid action binding")
        if self.target_field not in {"device_id","entity_id"} or self.portions_field == self.target_field:
            raise ValueError("Invalid action fields")
        target = self.target_value if self.target_value is not None else self.device_id
        if not isinstance(target,str) or not target.strip():
            raise ValueError("Explicit action target required")
        if self.target_field == "entity_id" and not ENTITY.fullmatch(target):
            raise ValueError("Invalid entity target")
        if self.fixed_portions is not None and (type(self.fixed_portions) is not int or not 1 <= self.fixed_portions <= 5):
            raise ValueError("Verified fixed quantity required")
        # No generic toggle or multi-step number/button transaction.
        if self.domain == "button" and (self.service != "press" or self.fixed_portions is None
                or self.target_field != "entity_id" or not target.startswith("button.")):
            raise ValueError("Button must have verified fixed quantity")
        if self.domain in {"number","input_number","switch","input_boolean"}:
            raise ValueError("Mutable settings are not atomic dispensing actions")

    def payload(self, portions):
        if type(portions) is not int or not 1 <= portions <= 5:
            raise ValueError("Expected 1–5 whole portions")
        target = self.target_value if self.target_value is not None else self.device_id
        data = {self.target_field:target}
        if self.fixed_portions is None:
            data[self.portions_field] = portions
        elif portions != self.fixed_portions:
            raise ValueError("Requested quantity differs from fixed action")
        return data


class AtomicDispensingAdapter:
    """One explicitly approved action, no retry. Acceptance is not delivery.

    invoke normalizes a completed blocking HA action to True, or returns
    a structured acknowledgement. Runtime must validate the chosen action
    schema and target ownership before approval; arbitrary user input is
    never forwarded as an action name at dispatch time.
    """
    def __init__(self,binding,*,available,invoke,timeout_seconds,ownership_lock):
        if not isinstance(binding,AtomicBinding):
            raise ValueError("Invalid binding")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
            raise ValueError("Explicit bounded timeout required")
        self.binding=binding
        self.available=available
        self.invoke=invoke
        self.timeout_seconds=timeout_seconds
        self.lock=ownership_lock

    async def __call__(self,portions):
        data=self.binding.payload(portions)
        async with self.lock:
            if self.available(self.binding.domain,self.binding.service) is not True:
                return False
            try:
                async with asyncio.timeout(self.timeout_seconds):
                    result=await self.invoke(self.binding.domain,self.binding.service,data)
            except asyncio.CancelledError:
                raise
            except Exception:
                return False
            if result is True:
                return True
            return (isinstance(result,dict) and result.get("status")=="acknowledged"
                    and type(result.get("portions")) is int and result["portions"]==portions
                    and result.get("device_id")==self.binding.device_id)
