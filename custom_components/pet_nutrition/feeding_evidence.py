"""Generic local HA evidence provider. No vendor API or service dependency."""
from datetime import datetime
from zoneinfo import ZoneInfo
from .feeding import FeedingEvidence
from .fallback import canonical_schedule
from .ledger import utc_stamp
from .local_sources import LocalSources, read_mass

class LocalEvidenceProvider:
    """Consume explicitly mapped HA states and owner-declared native schedule.

    A declared schedule is not live readback. The release gate stays closed
    until supervised fallback and independent accounting are validated.
    """
    def __init__(self,*,device_id,sources,read_state,declared_schedule,clock,max_age_seconds):
        if not isinstance(sources,LocalSources) or not isinstance(device_id,str) or not device_id.strip():
            raise ValueError("Explicit local source binding required")
        if type(max_age_seconds) is not int or max_age_seconds<=0:
            raise ValueError("Explicit freshness bound required")
        self.device_id=device_id
        self.sources=sources
        self.read_state=read_state
        self.declared_schedule=declared_schedule
        self.clock=clock
        self.max_age=max_age_seconds
        self.last_reason="not_read"
        self.last_observations={}

    async def __call__(self):
        now=utc_stamp(self.clock())
        observations={}
        for role in ("bowl_entity","dispensed_total_entity","consumed_total_entity","animal_weight_entity"):
            entity=getattr(self.sources,role)
            try:
                sample=self.read_state(entity) if entity else None
                observations[role]=read_mass(sample,now,self.max_age,
                    counter=role in {"dispensed_total_entity","consumed_total_entity"})
            except Exception:
                observations[role]=None
        self.last_observations=observations
        try:
            snapshot=dict(self.declared_schedule)
            if snapshot.get("device_id")!=self.device_id:
                raise ValueError("Device mismatch")
            canonical,_,digest=canonical_schedule(snapshot)
            day=datetime.fromisoformat(now).astimezone(ZoneInfo(canonical["timezone"])).date().isoformat()
        except Exception:
            self.last_reason="native_schedule_unverified"
            return None,None
        # Keep original declaration timestamp. Never relabel a manual
        # declaration as a fresh readback or promote counters to complete data.
        self.last_reason="local_accounting_coverage_unverified"
        return snapshot, FeedingEvidence(timestamp=now,day=day,
            native_schedule_fingerprint=digest,native_enabled=False,
            offline_fallback_verified=False,baseline_adequacy_approved=False,
            supervision_completed=False,accounting_complete=False,feeder_healthy=False,
            bowl_g=observations["bowl_entity"],external_extra_portions_upper=None,
            external_extra_grams_upper=None)
