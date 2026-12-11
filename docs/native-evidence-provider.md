# CATLINK native evidence provider

Connects a strictly device-bound read-only schedule callback to the scheduler evidence contract. Validates schedule structure, identity, timestamp and bounded freshness. No actual HA service invocation is registered by this module. The companion CATLINK development action is fresh2_read_native_schedule.

The provider deliberately leaves bowl mass, external supplemental portions and grams unknown; accounting_complete, supervision_completed and feeder_healthy are false. It does not accept a vendor completeness flag, top-five log records or bowl changes as proof of full daily dispensing coverage. Consequently the policy cannot dispense using this provider. The independent native schedule is not changed.

Remaining blocker: establish a verified full-history or cumulative dispensing source with event attribution, continuity/reset semantics, physical delivery evidence and external feeding coverage. Without that contract, unattended control remains unavailable. A live readback and hardware validation require separate authorization. Synthetic tests only.