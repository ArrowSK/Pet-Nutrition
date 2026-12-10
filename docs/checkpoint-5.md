# Checkpoint 5 — operating modes

Observation is the default for fresh and migrated entries. Advisory is an explicit choice in integration options. Unknown or legacy controlled-mode values fail closed to observation. No controlled-mode selector, actuator service, command queue, feeder dispatcher or automatic budget change is provided.

Advisory exposes read-only review status and reasons: missing approved budget, incomplete intake, unresolved evidence, unhealthy recording, missing/stale weight, unknown or exceeded owner-approved loss threshold. It recommends reviewing records or consulting the veterinarian, never a dispensing quantity. Even when synthetic complete data is passed to the policy, it only requests owner review. The current accounting layer cannot certify complete intake, so numeric feeding recommendations remain deliberately unavailable. The seven-day freshness rule is a provisional display/engineering rule, not a veterinary standard.

Two new read-only sensors expose active mode and advisory status; they read current entry options on polling, so switching modes does not require actuator registration. Full options-flow and sensor lifecycle tests remain outstanding. Static AST tests detect direct service dispatch calls but are not a comprehensive security proof.

No live Home Assistant access, CATLINK change, deployment or stable release.
