# Changelog

## 0.3.0 — 2026-12-14

- Discover attributed eating events, recover available Recorder history and export reported meals separately.
- Show estimated dry calories, a subtotal with overlap protection and the latest reported meal.
- Log wet food and treats from Nutrition. Preserve the existing five views and saved edits.
- Explain missing measurements and distinguish weight references from dated weigh-ins.

Update and restart Home Assistant. Keep the existing pet entry and operating mode.

## 0.2.1 — 2026-12-14

- Add a native sidebar dashboard automatically for new and existing pet profiles.
- Resolve entity IDs from the registry and keep navigation inside each pet’s dashboard.
- Preserve edited layouts across restarts and avoid replacing existing dashboards.
- Keep feeding mode, feeder schedules, notification settings and history unchanged.

Update and restart Home Assistant. No manual import or profile recreation is needed.

## 0.2.0 — 2026-12-14

First versioned GitHub release for Home Assistant and HACS.

- Track bowl mass, food profiles, corrected meal records, calorie budgets and weight trends.
- Preserve sparse cumulative readings and report cross-midnight increases separately.
- Store daily summaries locally and export up to 400 days of history at a time.
- Use optional local or selected HA notification destinations.
- Generate an optional five-view dashboard from the entity registry.
- Include standard and high-resolution integration icons.

### Upgrading from 0.2.0rc1

The integration code and storage schema are unchanged. This release adds versioned distribution, branding and installation documentation. Select 0.2.0 in HACS, download and restart Home Assistant. Keep the existing entry.

### Limitations

Observation is the default. Supervised feeding remains experimental and requires independent evidence and explicit approval per attempt. No unattended delivery has been verified. See the [user guide](docs/guide.md).
