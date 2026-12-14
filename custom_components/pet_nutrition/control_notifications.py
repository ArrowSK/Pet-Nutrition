"""Notification policy and delivery tracking; no configured transport or HA writes."""
import asyncio
from datetime import datetime
from .ledger import utc_stamp

MESSAGES = {
    "fallback_changed": ("critical", "Native feeding configuration changed. Supplemental feeding suspended. Check the feeder's independent schedule."),
    "fallback_unknown": ("critical", "Native feeding cannot be verified. Check actual food provision and the feeder schedule."),
    "feeder_offline": ("critical", "Feeder reports offline. Check food provision; native feeding execution is not confirmed."),
    "feeder_fault": ("critical", "Feeder reports a fault. Inspect the feeder and provide food manually if needed."),
    "baseline_missed": ("critical", "A native meal is independently reported missed. Check the bowl and provide food according to the approved plan."),
    "command_unknown": ("critical", "A dispensing attempt remains unresolved. Inspect the feeder; do not retry automatically."),
    "storage_failure": ("critical", "Feeding records cannot be safely persisted. Supplemental feeding suspended."),
    "reservoir_low": ("warning", "Feeder reports low food supply. Check and refill the reservoir."),
    "battery_low": ("warning", "Feeder reports low backup battery. Check the batteries."),
    "evidence_stale": ("warning", "Current feeder/accounting evidence is unavailable or stale. Supplemental feeding suspended."),
    "control_suspended": ("warning", "Supplemental feeding is suspended. Review the current status before rearming."),
    "ha_unreachable": ("critical", "Independent watchdog cannot reach Home Assistant. Check HA and actual food provision; feeder operation is unknown."),
    "watchdog_unknown": ("warning", "Independent watchdog check could not establish HA availability."),
}

def assess_control(*, status, unresolved, storage_healthy, feeder):
    """Only explicit observations establish hardware faults; unknown is not normal."""
    keys = set()
    reason = status.get("reason")
    if reason in {"schedule_changed", "baseline_changed", "timezone_changed", "device_mismatch"}:
        keys.add("fallback_changed")
    if reason in {"native_schedule_unverified", "approval_missing"}:
        keys.add("fallback_unknown")
    if reason in {"stale_or_future_evidence", "stale_evidence", "evidence_unavailable", "accounting_unknown", "prerequisites_missing"}:
        keys.add("evidence_stale")
    if unresolved is True or status.get("status") in {"reserved", "acknowledged", "unknown"} or reason == "unresolved_command":
        keys.add("command_unknown")
    if storage_healthy is not True:
        keys.add("storage_failure")
    for field, key in (("online", "feeder_offline"), ("healthy", "feeder_fault")):
        if feeder.get(field) is False:
            keys.add(key)
    for field, key in (("reservoir_low", "reservoir_low"), ("battery_low", "battery_low"), ("baseline_missed", "baseline_missed")):
        if feeder.get(field) is True:
            keys.add(key)
    if status.get("armed") is False and status.get("configured") is True:
        keys.add("control_suspended")
    return keys


class NotificationRouter:
    """Persist per-channel incident delivery and recovery state.

    Transports are explicitly selected injected callables. True means transport
    accepted the message, not that a human saw it. No delivery on construction.
    """
    def __init__(self, *, channels, save, repeat_seconds, snapshot=None):
        if type(repeat_seconds) is not int or repeat_seconds <= 0:
            raise ValueError("Explicit positive reminder interval required")
        if not isinstance(channels, dict) or any(
                k not in {"local", "notify", "companion", "telegram", "watchdog"} or not callable(v)
                for k, v in channels.items()):
            raise ValueError("Unsupported notification destination")
        self.channels = dict(channels)
        self.save = save
        self.repeat = repeat_seconds
        self.lock = asyncio.Lock()
        self.failed = False
        data = snapshot if snapshot is not None else {"schema": 1, "delivery": {}}
        if data.get("schema") != 1 or not isinstance(data.get("delivery"), dict):
            raise ValueError("Invalid notification journal")
        self.delivery = {}
        for channel, rows in data["delivery"].items():
            if not isinstance(rows, dict):
                raise ValueError("Invalid channel journal")
            self.delivery[channel] = {key: utc_stamp(stamp) for key, stamp in rows.items()
                                      if key in MESSAGES}

    def snapshot(self):
        return {"schema": 1, "delivery": {k: dict(v) for k, v in self.delivery.items()}}

    async def publish(self, active, now, *, resolved=()):
        """Recovery requires affirmative evidence, not absence of a warning."""
        active, resolved = set(active), set(resolved)
        if not (active | resolved) <= MESSAGES.keys() or active & resolved:
            raise ValueError("Invalid incident state")
        stamp = utc_stamp(now)
        current = datetime.fromisoformat(stamp)
        async with self.lock:
            if self.failed:
                raise RuntimeError("Notification journal unavailable")
            outcomes = {}
            for channel, send in self.channels.items():
                rows = self.delivery.setdefault(channel, {})
                for key in sorted(active | (resolved & rows.keys())):
                    recovery = key in resolved
                    previous = rows.get(key)
                    if not recovery and previous and (current-datetime.fromisoformat(previous)).total_seconds() < self.repeat:
                        continue
                    severity, message = MESSAGES[key]
                    if recovery:
                        severity, message = "info", "Condition no longer reported: " + key.replace("_", " ") + ". Verify food provision if needed."
                    payload = {"key": key, "severity": severity, "message": message,
                               "recovery": recovery}
                    try:
                        accepted = await send(payload) is True
                    except Exception:
                        accepted = False
                    outcomes[(channel, key)] = accepted
                    if not accepted:
                        continue
                    if recovery:
                        rows.pop(key, None)
                    else:
                        rows[key] = stamp
                    try:
                        await self.save(self.snapshot())
                    except BaseException:
                        self.failed = True
                        raise
            return outcomes
