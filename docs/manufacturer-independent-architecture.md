# Architecture correction

Supersedes earlier CATLINK-specific design notes. Core Pet Nutrition depends only on HA state/action contracts. No vendor API, integration dependency or hardcoded vendor service name. Existing observation entities, history and default dashboard are unchanged. Any feeder integration (or local DIY feeder) may supply compatible entities.

Implemented: generic explicit action bindings, fixed quantity button support, local source mapping and mass normalization, conservative movement/accounting helpers, local evidence provider and synthetic regression tests. Existing scheduler, persistence and notification logic retained. Manufacturer-specific development PRs are optional and not prerequisites.

Remaining: real HA entity selectors and binding approval, lifecycle integration, manual fallback approval with expiry and clear provenance distinct from live readback, locally persisted coverage/event accounting, calibrated mass limits and independent physical reconciliation, notification delivery and watchdog. Optional health/status mappings are not yet used by the provider. No invented complete coverage from sparse sensors. Current strict scheduler and runtime gate remain disarmed; this is a core refactor, not production activation. No live HA or hardware actions.
