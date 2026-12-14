# Controlled Feeding — development phase

Controlled feeding is a planned principal capability. This branch adds an executable, dependency-injected controller and synthetic tests; it is not connected to Home Assistant or CATLINK. Default remains observation. No device configuration, schedule or physical feeding action is performed by this development phase.

## Independent fallback

Prefer verified device-native Scheduled mode with a veterinarian/owner-approved adequate baseline, always enabled, including when HA is healthy. Reserve the entire scheduled allocation against the daily ceiling. HA supplies bounded additional portions only. Native Smart mode is a distinct bowl-refill mode; its maximum setting units and coexistence with manual dispensing require separate hardware validation. Do not assume Smart and Scheduled can run simultaneously. Never rely on HA to turn fallback on after HA has failed.

The CATLINK Fresh 2 Standard firmware V01.39 integration exposes Smart and Scheduled modes, schedule controls, manual 1–5 servings and a separate portion number/button. Cloud success is not physical confirmation. A safe production adapter needs a single atomic explicit-portion action (not a racing number/button pair), fresh schedule and error readback, independently reconciled external feeding, tested local schedule execution with HA/network/cloud absent, tested battery and appropriate manual fallback. Native schedule might be limited by bowl-full protection; verify this and clock/DST behaviour. No claim of offline operation is made from API readback.

## Control policy

Explicit approved plan and measured conservative portion upper mass, adequate native fallback, verified schedule fingerprint, completed supervised observation, fresh healthy evidence, complete accounting of manual/other supplemental dispenses. Never infer eating from bowl loss. Count the full native daily allocation and all HA attempted portions; reserve independently attributed external extra food. No automatic calorie reduction, no compensation or catch-up after outages. Bound each command by remaining daily portion/mass allowance and safe bowl capacity. A low bowl is a replenishment signal, not proof of intake. The current observation ledger cannot certify these inputs; remain disarmed.

Persist a reservation before dispatch, single serialized writer, no automatic retries. Acknowledgment is not delivery. Unresolved reservation blocks further control across restarts and midnight until independent reconciliation. All attempts retain their conservative budget reservation. Journal writes must be durable and atomic. Request IDs must be stable across retries, source ownership exclusive; enforce one feeder/one controller. Timezone and plan changes require reconciliation and disarm. The injected controller is not yet a production scheduler; the real adapter and persisted arming workflow are outstanding.

## Notifications

Provide local and opt-in mobile/Telegram delivery while HA is alive: unexpected schedule change, feeder offline, empty/low reservoir, jam, low battery, missed baseline meal, unknown command result, storage failure, stale data and control suspension. Distinguish cloud acknowledgment from physical confirmation. Coalesce repeats, notify recovery, do not report unverified feeding as successful.

HA cannot send its own outage alert while down. Independent NAS or external heartbeat monitor plus native CATLINK notifications (delivery must be tested) is required for HA outages. An outage alert means HA unreachable, not proof that the feeder is failing or succeeding. No new destination or credentials are configured here.

## Remaining release gates

1. Fix existing isolated HA CI and validate actual target version.
2. Implement atomic adapter, exclusive per-feeder ownership, durable journal integration, arming/disarming, verified accounting, notifications and dashboard.
3. Test native fallback offline and on backup power, including bowl-full protection, mode/schedule readback, DST, manual feeding, restart/timeout, ambiguous outcome and network loss. Hardware tests require separate owner authorization.
4. Owner/veterinarian approve actual fallback and daily limits; no values are invented. Verify food provision during prolonged outage, including wet-food arrangements.
5. No merge or deployment until explicit owner approval.
