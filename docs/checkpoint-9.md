# Checkpoint 9 — release-gate validation

Repository-only. Added cross-module regression tests and a separate isolated HA lifecycle CI job, pinned to pytest-homeassistant-custom-component 0.13.316 (target harness availability/version must be confirmed by actual CI). The lifecycle fixture uses synthetic sources, migration, local meal logging, unload and restart; no physical feeder, network credentials or production host.

Corrected out-of-order observations after unavailable samples using persisted watermarks; restart seeds cached bowl mass for diagnostics but counter increments are re-baselined. Manual food and weight persistence failures now flag unhealthy recording; future food timestamps are rejected; alert setting bounds match the options form.

Release gates still open: real CI result from the isolated job; HA 2026.12.1 compatibility; frontend rendering and accessibility; one-year high-frequency storage performance and bounded compaction; crash fault injection; verified intake attribution; automatic scale integration; embedded meal UI. Pure unit tests and static no-service-call checks do not prove full production safety. No merge, installation or deployment.
