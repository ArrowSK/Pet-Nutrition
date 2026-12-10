# Atomic dispensing adapter — milestone 2

The existing CATLINK Fresh 2 implementation uses a mutable manual portion number and a separate dispense button. Its device method serializes a cloud request, but the two HA actions are not an atomic explicit-portion operation. The existing CATLINK service registry does not expose a dedicated atomic dispense action. Do not emulate it with number.set_value plus button.press, or bypass the integration using request_api.

This commit implements the Pet Nutrition adapter and tests against a strict proposed contract. It does NOT register or invoke a real HA action, modify CATLINK, or enable Controlled Feeding.

## Proposed CATLINK contract (not currently available)

Action: catlink.fresh2_dispense_portions
Input: device_id (HA registry identity), portions (strict integer 1–5).
Response: {"device_id": "<same HA device>", "portions": 2, "status": "acknowledged"}.

A future CATLINK change must resolve exactly one opted-in Fresh 2 Standard device, acquire its existing control lock, refresh details, verify scheduled mode and fallback enabled, and issue exactly one explicit foodOutNum POST without changing the mutable manual quantity. No retries, redirects or optimistic physical delivery. Rejections, timeouts, missing/mismatched responses and cancellation are uncertain to the controller; its pre-dispatch reservation survives and blocks further attempts. A cloud acknowledgment is not physical confirmation.

The adapter accepts only the proposed action, explicit device binding, injected service availability and invocation functions, bounded timeout, and shared ownership lock. The runtime must use a blocking HA response-capable invocation and ensure one controller per feeder. No automatic discovery or arbitrary action names. Availability does not imply compatibility or verified hardware readiness.

## Release blockers

The CATLINK-side action requires a separate reviewed repository change; this commit does not alter that repository. Until it exists and is validated, the adapter fails closed. Native schedule verification, device-side race protection against app/manual feeding, durable command storage, scheduler, notifications and isolated lifecycle/hardware validation remain outstanding. The existing controller must remain disarmed.
