# Automatic scheduler and reconciliation — milestone 4

Development-only orchestration connects the fallback verifier, approved plan and guarded feeding controller with injected evidence provider, clock, dispensing adapter and durable storage callback. It registers no HA timer, service or device connection. A later runtime must supply atomic storage and exclusive ownership of each feeder; this module does not claim that a real storage backend has been validated.

- Persist plan, fallback approval, evaluation watermark and command journal together. Every restart is disarmed even if approvals were stored. Explicit arming validates current native schedule and independent accounting without dispensing.
- Each tick evaluates only the present opportunity. UTC time buckets prevent repeated evaluations, and the watermark is saved before dispatch. No catch-up, replay or missed-meal compensation. Native meal guard is an explicitly configured exclusion window around each enabled native meal, using device-local time. No default portion quantity, interval or nutritional allowance.
- Recheck native schedule before every decision. Drift, stale data and missing evidence disarm supplemental control; native schedule is never modified. The read-only evidence provider must independently establish accounting completeness and health, not infer consumption from bowl changes.
- Persist command reservation before the adapter. Cloud acknowledgment, uncertain response and cancellation remain unresolved. Disarm after any attempted command until independent reconciliation; all attempted food remains reserved against the daily budget. Reconciliation never automatically re-arms. Pending commands survive restart and midnight.
- Reject plan changes while pending commands exist and reject timezone changes with an existing journal pending a reviewed migration.
- Storage failure fails closed. A storage callback must provide durable atomic commit; no real backend or lifecycle guarantees yet.

## Remaining integration work

CATLINK readback contract and fresh independent accounting provider; real HA storage and timer lifecycle; exclusive per-feeder ownership across config entries; arming and reconciliation UI/services with authorization; notification delivery; real version compatibility; offline, DST, clock-jump, native meal and external manual feeding concurrency tests. Recheck evidence immediately before transport dispatch in the eventual production adapter, including timing and schedule identity; this development implementation cannot eliminate external app/device races or guarantee actual delivery. No automatic recovery or autonomous operation is enabled in production. No live HA or hardware actions.
