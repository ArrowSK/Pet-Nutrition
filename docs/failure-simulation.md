# Checkpoint 7 — failure simulation and isolated integration testing

Seven cross-module synthetic tests connect the actual feeding scheduler, fallback verifier, atomic adapter, command journal and incident router. They cover concurrent ticks, timeout and restart across midnight, cancellation, storage failure after dispatch, unavailable action, schedule drift and conservative daily budget reservation. Native configuration is unchanged throughout. No hardware/network requests.

The HA lifecycle test was failing before setup with Integration not found on HA 2026.2.3. The revised isolated fixture explicitly copies the checkout into the temporary HA config directory, refreshes discovery, and asserts the integration is discoverable before the existing migration/setup/unload/reload test. This is a proposed fixture correction pending CI; it does not suppress errors or replace the lifecycle test with a mock.

Remaining release blockers: target HA version testing (actual installed version not independently checked), CATLINK-side CI, real HA scheduler/store/readback/notification wiring, real destination and independent watchdog runner, physical verification, external concurrent feeding race, annual storage performance and frontend rendering. Synthetic passes do not certify these. No main merge, deployment, live HA access or feeder changes.
