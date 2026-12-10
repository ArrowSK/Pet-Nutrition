# Checkpoint 2 — observation evidence ledger

Repository-only development. The HA integration listens to configured mass entities and persists evidence in a per-entry HA Store. Existing entity IDs and dashboards are unchanged. No feeder control exists.

- A first reading or changed source establishes a baseline, not a quantity.
- Counter increments are device-reported evidence, not independent verification of ingestion. A decrease is a reset with unknown intervening mass.
- Bowl changes above a provisional 2 g observation tolerance are explicitly unreconciled. They are never automatically credited as consumption, even without a counter. The tolerance and 15-minute freshness boundary are engineering defaults, not calibrated feeder accuracy; both need isolated validation and future configurability.
- Missing samples and long intervals produce gaps. Session starts discard baselines to avoid claiming consumption across downtime. Duplicate events and out-of-order samples cannot add quantities.
- No calorie totals, manual logging UI, or consumption estimates are exposed yet. The evidence model reserves distinct categories for later validated inputs.
- Persistence writes occur after observations; a failed write suspends recording. Storage is not an actuator command journal.

Limitations: full HA lifecycle, crash recovery, storage performance, retention/compaction, event ordering, restart gap diagnostics, configurable freshness and source calibration remain unvalidated. The current Store rewrites the ledger for each observation and is not suitable for unrestricted year-long high-frequency production use. Bounded storage and coalescing are required before release. Do not deploy this checkpoint.

Tests use synthetic data only. No live HA or CATLINK access.
