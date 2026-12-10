# Checkpoint 7 — storage and reporting

Repository-only development. Daily reporting derives from dedicated persistent nutrition, evidence and weight stores rather than Recorder. Export a local date range of up to 400 days (including a full year). Empty days have blank unknown quantities, not fabricated zeros; sample counts are not temporal coverage. Device-reported mass is separate from owner-logged calories. CSV is returned as an action response; no filesystem export, overwrite or network transfer.

Nutrition snapshot schema 2 migrates schema 1 with unchanged original meals, profiles and budgets. Corrections append stable IDs, reason, replacement grams and UTC timestamp; the most recent correction by timestamp and ID determines effective quantity. Original meal and profile are preserved. Repeated identical corrections are idempotent. Correction history is persisted; correction of dates, profiles, weights and budgets is deferred.

Evidence writes are coalesced at 60-second intervals and flushed on orderly unload. Manual records remain immediately saved. A crash can lose unflushed observations (normally up to one minute, longer if scheduling or I/O is delayed); restart discards baselines. This is observation data only, not a command journal. Flush errors suspend evidence recording.

No automatic retention deletion or compaction is implemented in this increment: all records are retained, avoiding irreversible loss. Full-file snapshot growth, bounded storage, performance benchmarking, persistent coverage metrics, weight/budget correction audit and crash fault-injection remain release blockers. Reports are generated on demand, not materialized daily records; historical date grouping follows the currently configured timezone. Changing timezone may reassign local dates. Test HA response services and lifecycle in isolation before release.

No live HA, CATLINK or production changes.
