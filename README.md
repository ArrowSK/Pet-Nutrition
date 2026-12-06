# Pet Nutrition

Observation-first Home Assistant custom integration for pet nutrition. Version 0.1.0 is a development preview, not a medical device or an automatic feeding controller.

## What works in this milestone
- UI configuration for one pet per config entry.
- Read-only observation of a selected feeder bowl mass sensor.
- Optional independent, verified cumulative consumed and dispensed mass sensors, normalized to grams.
- Long-term HA statistics for available mass and verified cumulative totals.
- Restored manual body-weight entry, target weight and dry-food energy density.
- Native Lovelace dashboard example; no additional frontend dependency.

## Install for development
Add this repository as a custom Integration repository in HACS after the code is merged and validated, or copy custom_components/pet_nutrition into the HA configuration directory. Restart HA and add Pet Nutrition under Devices & services. Select the calibrated food tray mass sensor. Only select cumulative mass sources that have been independently verified to represent grams consumed or dispensed, not portion counts, the last event, or bowl weight. Leave them blank when unavailable. Enter current weight and target with veterinary guidance. Body weight is a manually entered observation, not an automatic scale.

## CATLINK compatibility
The CATLINK Feeder Pro exposes calibrated tray mass and recent feeding records; the reviewed code does not establish a reliable cumulative consumed counter. Therefore bowl monitoring is available independently of consumption statistics. This integration does not infer eating from a decrease in bowl weight, does not call CATLINK's API, and cannot dispense food. Cumulative data begins when a verified source is configured; missing readings are unavailable, never silently zero.

## Dashboard
Copy the example in dashboards/observation.yaml into a new YAML dashboard or adapt the cards in the UI. Substitute actual entity IDs from Settings > Devices & services. Entity IDs vary by profile and installation. Recorder must include the sensors; HA long-term statistics retain hourly aggregates, not raw events. No historical purchase data is imported.

## Development
Run python -m unittest discover -s tests -v. This suite checks pure unit normalization; HA lifecycle and real hardware validation are required before release. See docs/safety.md for release gates. No feeding or diet changes are implemented in v0.1.
