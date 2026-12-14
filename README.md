# Pet Nutrition

<p align="center">
  <img src="assets/banner.svg" alt="Pet Nutrition — observation-first nutrition and weight tracking for Home Assistant" width="100%">
</p>

**Understand your pet’s nutrition, monitor weight trends and make informed feeding decisions — in Home Assistant.**

Pet Nutrition is a local, observation-first custom integration designed for long-term nutritional monitoring. It brings feeder measurements, manually recorded meals, body weight and owner-approved targets into one place, with optional supervised control.

![Platform: Home Assistant](https://img.shields.io/badge/Home%20Assistant-Custom%20integration-18BCF2?logo=homeassistant&logoColor=white)
![Processing: Local](https://img.shields.io/badge/Processing-Local-64748b)
![Status: Development](https://img.shields.io/badge/Status-Development%20preview-orange)
![Feeding control: Supervised](https://img.shields.io/badge/Feeding%20control-Supervised-64748b)

[Features](#features) · [Dashboard](#dashboard) · [Compatibility](#compatibility) · [Getting started](#getting-started) · [Development](#development)

> [!IMPORTANT]
> **0.2.0rc1 · Evaluation only.** Observation is the default. An administrator can explicitly authorise a single real fixed-button action in Supervised mode with independent evidence. Review the [control contract and limitations](docs/release-candidate.md) before testing.

## Features

| Nutrition | Weight management | Monitoring |
| :--- | :--- | :--- |
| Dry food, wet food and treats | Dated weigh-ins | Bowl mass and sensor freshness |
| Food-specific energy profiles | 7- and 30-day trends | Data-quality diagnostics |
| Owner-approved calorie budgets | Progress towards a target | Opt-in local HA notifications |
| Auditable meal corrections | Configurable loss-rate threshold | Persistent alert cooldown |
| Daily CSV reports | Descriptive target-date estimate | Observation, Advisory and Supervised modes |

Historical records are stored locally, independently of Home Assistant Recorder retention. Reports support up to 400 calendar days per export, including a full year. Missing measurements remain unknown rather than being converted to zero.

## Dashboard

Five dedicated views organise everyday information separately from configuration and diagnostics. The dashboard uses native Home Assistant Sections, tiles, charts and detail dialogs, without custom frontend dependencies.

| View | Purpose |
| :--- | :--- |
| **Overview** | Today's logged intake, approved budget, bowl mass and weight progress. |
| **Nutrition** | Food categories, calorie accounting, logged-day averages and food logging instructions. |
| **Weight** | Manual weigh-ins, target weight, historical measurements and trends. |
| **Health** | Data quality, unresolved feeder evidence and monitoring alerts. |
| **Settings** | Nutrition parameters, operating mode and configuration guidance. |

<details>
<summary><strong>Dashboard generation and entity mapping</strong></summary>

The new dashboard builder resolves entity IDs from config-entry and unique-ID identities instead of guessing names. It supports renamed entities and multiple pet profiles.

For isolated development, use a synthetic or explicitly supplied registry export:

```bash
python scripts/render_dashboard.py --registry entities.json --entry-id YOUR_ENTRY_ID --output pet-nutrition.yaml
```

The generator works offline, refuses to overwrite an existing output and does not install a dashboard. The existing [observation example](dashboards/observation.yaml) remains available.

The design follows Apple HIG-inspired clarity and Material-inspired grouping and hierarchy. Actual visual rendering, accessibility and navigation are still awaiting isolated frontend validation. Food logging currently uses native HA action forms rather than an embedded meal composer.

</details>

## Operating modes

| Mode | Behaviour |
| :--- | :--- |
| **Observation** · default | Record measurements, display trends and review data quality. |
| **Advisory** · opt-in | Identify missing records and conditions requiring owner review. No quantitative feeding prescription. |
| **Supervised** · opt-in | One administrator-confirmed attempt, with independent verification, durable reservation and manual reconciliation. |

Notification delivery is optional through the local drawer and a selected HA notify entity. No mode modifies native schedules or changes calorie targets.

## Compatibility

Pet Nutrition accepts a calibrated bowl-mass sensor and, optionally, independently validated cumulative mass counters. Each pet is configured through a separate integration entry.

### CATLINK

The companion [CATLINK integration](https://github.com/ArrowSK/catlink) can provide feeder measurements. A compatible calibrated bowl-mass source can be used without a reliable consumption counter.

| Evidence | Interpretation |
| :--- | :--- |
| Bowl mass | Food currently measured in the tray |
| Dispensing counter | Device-reported dispensed mass |
| Consumption counter | Device-reported mass; independent verification required |
| Owner-recorded meal | Explicitly logged consumption |
| Missing or unreconciled measurements | Unknown, not zero |

A reduction in bowl mass is not proof of eating. Spillage, cleaning and manual removal can produce the same change. Device reports and manually logged calories remain separate to avoid double counting.

Pet Nutrition uses Home Assistant entities. It has no CATLINK API dependency. Ordinary CATLINK measurements alone cannot authorise dispensing.

## Getting started

> [!WARNING]
> The current branch is intended for isolated development and testing only. Follow the [release gates](docs/release-candidate.md) before considering installation or an upgrade.

Once a version has been validated and approved for deployment, the intended setup is:

1. Add this repository as a custom **Integration** repository in HACS, or use the reviewed component under `custom_components/pet_nutrition`.
2. Add **Pet Nutrition** in Home Assistant's Devices & services.
3. Select a calibrated bowl-mass sensor. Leave optional counters unconfigured unless their cumulative mass semantics have been independently verified.
4. Enter measured body weight, target weight and food energy density using owner-approved parameters.
5. Begin in Observation mode, configure food profiles and review the quality of recorded data.

No dietary target or calorie budget is automatically prescribed. Body weight is manually recorded; automatic scale integration is not yet implemented.

## Development

The standalone test suite covers mass normalization, configuration migration helpers, reconciliation, nutrition accounting, weight trends, advisory safeguards, dashboard mapping, reporting and alerts.

```bash
python -m compileall -q custom_components
python -m unittest discover -s tests -v
```

The isolated workflow runs synthetic lifecycle and control tests. The [target Core smoke test](scripts/ha_smoke.py) uses a temporary configuration. The year simulation processes 105,120 synthetic readings and checks retained counts, local dates and mass conservation. It is not a Raspberry Pi endurance benchmark.

### Documentation

Read the [current candidate guide](docs/release-candidate.md) for storage, permissions, independent evidence, supervised control, testing and rollback. Other checkpoint documents describe earlier development stages.

## Safety and privacy

Records are processed locally. A configured notification service may forward the profile title and warning text externally. Keep notifications local if that is unsuitable. Unattended operation, physical delivery and browser rendering have not been verified. This integration cannot establish actual appetite from feeder measurements.

Use measured data and veterinary guidance when planning dietary changes.

---

Developed for Home Assistant by [ArrowSK](https://github.com/ArrowSK). Report issues and suggestions through [GitHub Issues](https://github.com/ArrowSK/Pet-Nutrition/issues).
