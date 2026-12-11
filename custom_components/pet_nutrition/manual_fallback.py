"""Owner-declared fallback; no live schedule readback claim."""
from dataclasses import dataclass
from datetime import datetime
from .fallback import canonical_schedule, FallbackApproval
from .ledger import utc_stamp

@dataclass(frozen=True)
class ManualFallback:
    approval: FallbackApproval
    expires_at: str
    native_schedule: dict

    def __post_init__(self):
        _,baseline,digest=canonical_schedule(self.native_schedule)
        if (self.native_schedule.get("device_id")!=self.approval.device_id
            or self.native_schedule.get("timezone")!=self.approval.timezone
            or digest!=self.approval.fingerprint or baseline!=self.approval.baseline_portions):
            raise ValueError("Declaration and approval mismatch")
        if datetime.fromisoformat(utc_stamp(self.expires_at))<=datetime.fromisoformat(utc_stamp(self.approval.approved_at)):
            raise ValueError("Expiry must follow approval")

    def status(self, now, *, native_enabled=None):
        current=datetime.fromisoformat(utc_stamp(now))
        _,baseline,digest=canonical_schedule(self.native_schedule)
        valid=(datetime.fromisoformat(utc_stamp(self.approval.approved_at))<=current
               <datetime.fromisoformat(utc_stamp(self.expires_at))
               and digest==self.approval.fingerprint
               and baseline==self.approval.baseline_portions
               and self.native_schedule.get("device_id")==self.approval.device_id)
        return {"provenance":"owner_declared","approval_current":valid,
                "live_schedule_verified":False,"native_enabled_reported":native_enabled,
                "baseline_portions":baseline,"may_supplement":False}
