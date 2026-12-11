"""Read-only evidence bridge for the CATLINK native schedule action.

No complete dispensing ledger has been validated for this device. The
provider intentionally cannot establish accounting completeness or arm control.
"""
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
from .feeding import FeedingEvidence
from .fallback import canonical_schedule
from .ledger import utc_stamp


class NativeEvidenceProvider:
    def __init__(self, *, device_id, read_schedule, clock, max_age_seconds,
                 timeout_seconds):
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("Explicit device identity required")
        for value in (max_age_seconds, timeout_seconds):
            if type(value) is not int or value <= 0:
                raise ValueError("Explicit positive time bounds required")
        self.device_id = device_id
        self.read_schedule = read_schedule
        self.clock = clock
        self.max_age = max_age_seconds
        self.timeout = timeout_seconds
        self.last_reason = "not_read"

    async def __call__(self):
        try:
            async with asyncio.timeout(self.timeout):
                snapshot = await self.read_schedule(self.device_id)
            if not isinstance(snapshot, dict) or snapshot.get("device_id") != self.device_id:
                raise ValueError("Device identity mismatch")
            canonical, _, digest = canonical_schedule(snapshot)
            stamp = utc_stamp(snapshot["timestamp"])
            current = datetime.fromisoformat(utc_stamp(self.clock()))
            age = (current - datetime.fromisoformat(stamp)).total_seconds()
            if not 0 <= age <= self.max_age:
                raise ValueError("Stale schedule")
            day = current.astimezone(ZoneInfo(canonical["timezone"])).date().isoformat()
        except Exception:
            self.last_reason = "native_schedule_unverified"
            return None, None
        # Do not accept a vendor-supplied completeness boolean. No verified
        # daily dispensing source, physical delivery or bowl evidence exists.
        self.last_reason = "complete_dispensing_history_unverified"
        return snapshot, FeedingEvidence(
            timestamp=stamp, day=day, native_schedule_fingerprint=digest,
            native_enabled=True, offline_fallback_verified=False,
            baseline_adequacy_approved=False, supervision_completed=False,
            accounting_complete=False, feeder_healthy=False,
            bowl_g=None, external_extra_portions_upper=None,
            external_extra_grams_upper=None)
