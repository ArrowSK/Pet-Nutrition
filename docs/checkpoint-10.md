# Checkpoint 10 — release preparation

Added a release-gate checklist and future migration/rollback procedure in release-candidate.md. Fixed the confirmed asynchronous fixture setup error by enabling pytest asyncio auto mode, and made the actual installed HA version visible in CI. The previous failure was a fixture error, not proof of an integration defect or compatibility. Target-version testing remains outstanding. Do not treat this as a release candidate approved for production. No version bump, main merge, tag or release.
