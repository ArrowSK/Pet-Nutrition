# Controlled Feeding notifications — checkpoint 5

Implemented pure incident assessment, per-destination delivery tracking, cooldown, affirmative recovery and independent reachability state machine. No HA services, Telegram credentials, mobile devices, NAS tasks or external requests are configured.

## Delivery design

Explicit opt-in per destination: local HA persistent notifications, Companion App and Telegram. Inject only selected transport functions. The external watchdog uses its own independently configured destination, not an HA notification service. Each destination tracks acceptance separately; acceptance is not evidence that a human read the message. Failed delivery is not marked successful. Retry scheduling, backoff and transport timeout must be supplied by the eventual runtime; no retry loop here. A crash between delivery and journal persistence can duplicate an alert. Storage failure stops journaled delivery and must be surfaced independently.

Critical: native fallback drift/unverifiable, feeder offline/fault, independently verified missed native meal, unresolved command, storage failure, HA unreachable. Warning: reservoir or battery low, stale evidence, suspended control, uncertain watchdog result. Hardware conditions require explicit evidence; absence of evidence is not recovery. Recovery is an affirmative condition, never inferred from a missing sensor. Messages never claim food delivery from cloud acknowledgement.

## Independent watchdog

Run outside HA, for example on a separately authorized NAS process. Inject a read-only reachability probe; distinguish confirmed probe failure from a probe/configuration error. Persist state and use explicit consecutive failure and recovery thresholds. Duplicate or older timestamps do not increment counts. On HA recovery, report reachability only, not feeder success. A LAN-only watchdog cannot notify during a total Internet outage unless it has an independent communication route. NAS/router power and network failure remain common-mode risks. The state machine is implemented, not an installed daemon or actual probe.

## Remaining integration

Connect scheduler and feeder evidence to the policy, supply real HA notification transports with validated explicit destinations, durable journal, timeout/backoff, recovery mapping, independent watchdog runner and deployment instructions. Test actual delivery to owner-selected recipients, offline/battery/native meal operation, and independent outage detection in a separately authorized supervised task. No live access or changes in this checkpoint.
