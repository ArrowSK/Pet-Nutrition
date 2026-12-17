# Changelog

## 0.4.1 — 2026-12-17

- Track grams and estimated calories automatically by day, Monday-based week and calendar month. Open **Nutrition → Reports and foods** for the tables, CSV or printable veterinary PDF. The detailed PDF is selected by default.
- Repair partial CATLINK meals from newer snapshots of the same session, including updates across midnight. Recognise explicit ounce readings.
- Discover compatible Home Assistant meal sensors and event entities. Use a configured cumulative consumption counter on dates without meal events. Dispensing and bowl changes never inflate intake.
- Keep the existing profile. Update and restart Home Assistant once. Startup checks up to 30 days of available Recorder history. Missing records cannot be reconstructed. For CATLINK, leave the meal override empty for discovery or select Last log.

## 0.4.0 — 2026-12-16

- Review meals, weight and alerts on a compact overview. Open the diary and weigh-in form directly.
- Open **Nutrition → Reports and foods** as a Home Assistant administrator. Review daily, Monday-based weekly or monthly totals over 7, 30, 90 or 365 days, or select up to 400 dates.
- Download a one-page A4 veterinary PDF with an optional daily appendix. [Preview a synthetic sample](https://github.com/ArrowSK/Pet-Nutrition/blob/0.4.0/docs/sample-vet-report.pdf).
- Use **Log food → Saved foods** to save a product by name, category and label kcal per 100 g. Select it again, enter grams eaten and preview calories before logging.
- Feeder reports remain estimates. Overlapping dry food stays separate. Historical feeder calories use the current density and the integration cannot identify a feeder product by name.

Update and restart Home Assistant. Keep the existing pet entry. Allow Home Assistant to install ReportLab on first load. The local reports panel needs no separate frontend installation. Existing custom dashboards keep their edits. Matching Nutrition and logging sections get report shortcuts in memory. See the [guide](https://github.com/ArrowSK/Pet-Nutrition/blob/0.4.0/docs/guide.md#reports-and-foods) for direct access.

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
