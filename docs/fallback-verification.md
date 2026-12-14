# Independent native fallback — milestone 3

The native CATLINK Scheduled mode stays enabled at all times. An owner-approved adequate daily baseline is reserved against the full daily dry-food ceiling; only supplemental portions can be controlled by HA. No automatic schedule edits or mode changes are performed.

## Read-only configuration and verification

The canonical snapshot contains the HA device identity, fresh observation timestamp, explicit device timezone, native mode, global enabled flag, native bowl-limit setting and daily slots with HH:MM, integer portions, enabled boolean and verified daily recurrence. Only all-seven-day recurrence is accepted initially. Ambiguous values, duplicate times, missing fields or no enabled meals block supplemental control. The SHA-256 fingerprint is order-independent but sensitive to time, quantities, enabled flags, timezone and bowl-limit changes. It is not a security signature or proof of physical execution.

An explicit fallback approval binds the device, exact schedule fingerprint, baseline portions, timezone, approval timestamp and prior offline-test timestamp/reference. Approval attests nutritional adequacy; it does not calculate or validate a diet. No preset quantities, times or thresholds are supplied. The fresh readback must match both approval and feeding plan. Stale/future data, missing approval, mode/enable drift, device mismatch and any schedule/limit/timezone change prevent supplemental feeding. The verifier returns a structured reason for future notifications and dashboard. A mismatch does not disable or repair native feeding.

## Physical verification procedure (future separately authorized supervised task)

1. Establish veterinarian/owner-approved baseline and daily ceiling, including wet food provision during an extended outage. Measure actual portion distribution and a conservative upper mass.
2. Configure native Scheduled mode in the official app; record approved schedule, device timezone, bowl-full protection and enabled meals. Confirm independent battery capacity and expiry of food supplies.
3. Observe actual native meals on mains and backup power with HA unavailable, then with network/cloud unavailable; verify the correct portion, timing and no duplicate or missed meals. Test clock/DST behaviour, bowl-full protection and recovery. Do not disconnect essential infrastructure without a separate approved test plan and human supervision.
4. Record the results against the exact device and fingerprint; require explicit approval before arming.
5. On drift or unconfirmed feeding, suspend supplemental control and notify the owner. Native baseline stays on. Check actual food provision manually; never assume API success means feeding success.

## Status

Pure verification module and synthetic tests are implemented. The CATLINK readback action, production scheduler wiring, durable approval storage and notification delivery need integration work. Offline operation and hardware behaviour are unverified. No live HA access, CATLINK configuration changes or physical feeding commands.
