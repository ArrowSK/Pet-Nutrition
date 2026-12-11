# Controlled Feeding dashboard and settings — checkpoint 6

The existing dashboard remains unchanged by default. An explicit offline generator flag adds a native Sections development preview with one top-level Controlled Feeding view and two subviews (Feeding setup, Feeding safety). Existing registry identities are reused; no fabricated live entities or actuator actions. Only navigation and more-info actions are present. No dashboard installation.

```bash
python scripts/render_dashboard.py --registry entities.json --entry-id YOUR_ENTRY_ID --output feeding-preview.yaml --control-preview
```

The preview distinguishes unavailable runtime, unknown allowance, native fallback not verified, and unavailable arming. It does not display synthetic numbers as real measurements. The pure presentation model and draft settings validator provide the contract for future real entities/forms: explicit plan, fallback approval, timing, notification opt-ins, journal history (latest 20), attempted and independently confirmed command portions. Remaining supplemental allowance is unknown without complete external accounting. Draft configuration never arms or writes storage.

Actual HA settings forms, runtime entity registration, command reconciliation UI, authorization, arming/disarming actions and visual rendering remain blocked pending the runtime and lifecycle work. No clickable fake controls, no production deployment. Existing Observation and Advisory modes remain unchanged.

UX intent: clear top-level status, progressive disclosure, native cards, accessible text labels independent of color, no automatic diet values. Actual rendering and Apple/Material-inspired design quality require isolated frontend review; no formal compliance claimed.
