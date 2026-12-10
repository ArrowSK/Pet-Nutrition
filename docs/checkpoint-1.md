# Checkpoint 1: configuration foundation

Development branch only. No production deployment or feeder actions.

- Config-entry v1 to v2 migration preserves entry ID, data, existing entity unique IDs and restored number values. The only supported operating mode is observation.
- Reconfigure allows addition of previously unconfigured, independently verified mass counters. Existing sources are locked because changing their underlying semantics could corrupt historical statistics. Full source replacement with separate statistics continuity is deferred.
- Options exposes observation mode only; there are no feeding services or default calorie budgets.
- Existing dashboard, sensors and number platforms are unchanged.
- The tests cover pure configuration migration and source integrity. Full Home Assistant lifecycle and target-version validation remain required before release. No claim of production compatibility.
- Rollback: restore previous integration code and corresponding v1 config entry backup in a separately authorized deployment. Do not downgrade migrated config entries blindly.

No live installation access is required for this checkpoint.
