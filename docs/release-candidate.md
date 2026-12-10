# v0.2 development release candidate — NOT approved for deployment

This is a release preparation document, not a released version. Main and manifest remain at 0.1.0; no tag or release is created.

## Scope
Observation by default; opt-in qualitative Advisory; local logging and diagnostics. No autonomous feeding, no executable dispatcher, no automatic budget changes. Actual ingestion remains unverified. Daily CSV and weight trends are descriptive and partial. No CATLINK changes.

## Release gates
- [x] Checkpoints 1–8 standalone regression CI passed.
- [x] Checkpoint 9 standalone CI passed (68b848a9abf93c279e4351e7b4a020ef1728f45b).
- [ ] Isolated HA lifecycle CI: initial runs failed during async fixture setup. Enable pytest asyncio auto mode and rerun. Harness 0.13.316 installed HA 2026.2.3; passing this test does not certify 2026.12.1.
- [ ] Target HA 2026.12.1 lifecycle, options, registry, services, notifications, migration and clean unload.
- [ ] Storage performance at representative high-frequency input for 365 days; bounded retention/compaction preserving daily totals and audit trail.
- [ ] Crash recovery and fault injection for all stores; no silent false intake, duplicate events or data loss beyond explicitly documented policy.
- [ ] Render native dashboard in isolated HA; test navigation, mobile widths, dark/light themes, accessibility and actual service forms. Illustrations are not screenshots.
- [ ] Verify explicit source semantics on hardware separately; actual consumption and appetite inference unavailable until then.
- [ ] Review security, source attribution and no-actuator invariants, including negative tests.
- [ ] Owner approval before merge, release, installation or any live access.

## Migration plan (future, owner-authorized only)
1. Record installed integration and HA versions and preserve a restorable backup including config entries, entity registry, custom component, dedicated stores and existing dashboard. Do not start migration without a tested backup.
2. Rehearse on isolated HA with synthetic data; verify the v1-to-v2 config entry migration preserves IDs and observation mode. Nutrition schema 1 loads as schema 2 with unchanged historical records.
3. Validate new entities against actual registry identity; generate a separate dashboard offline, never replace the existing one. Keep original dashboard and schedules intact.
4. Only after approval and all applicable gates, install the exact reviewed candidate in a separately authorized maintenance window. Verify existing entities, availability, logs, persistent data and no changes to feeder schedules or hardware state.
5. Keep notifications off until explicitly enabled. Do not configure unverified cumulative counters as actual ingestion.

## Rollback plan (future, owner-authorized only)
If setup, migration, entity identity, storage, dashboard or safety checks fail, stop the candidate and restore the known-good component plus matching backed-up entry/registry/store state using the tested restoration procedure. A code downgrade alone may not reverse data migrations. Preserve post-backup logs separately for review, do not overwrite or delete them automatically. Restore only affected components where possible; whole-system restore requires separate evaluation. Verify the original installation and dashboard after restoration.

## Explicit non-goals
No live HA inspection, backup, reload, restart, installation, dashboard changes, feeder commands, main merge, tag or release as part of this repository task.
