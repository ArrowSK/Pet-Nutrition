# Changelog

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
