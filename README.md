# Pet Nutrition

![Pet Nutrition for Home Assistant](assets/banner.svg)

[![GitHub release](https://img.shields.io/github/v/release/ArrowSK/Pet-Nutrition?label=Release)](https://github.com/ArrowSK/Pet-Nutrition/releases/latest)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.8.0%2B-18BCF2)](https://www.home-assistant.io/)
[![HACS custom repository](https://img.shields.io/badge/HACS-Custom%20repository-41BDF5)](https://github.com/ArrowSK/Pet-Nutrition)

Track meals, bowl weight and body weight in Home Assistant. Pet Nutrition stores history locally and works with compatible Home Assistant sensors from any manufacturer. Each pet has a separate profile.

**Observation is the default.** Adding a pet does not dispense food or change the feeder schedule.

[Release notes](https://github.com/ArrowSK/Pet-Nutrition/releases/latest) · [User guide](docs/guide.md) · [Report an issue](https://github.com/ArrowSK/Pet-Nutrition/issues)

## Installation

Requires Home Assistant **2026.8.0 or newer** and a calibrated bowl mass sensor. No additional cloud account is required by Pet Nutrition. Your feeder integration may still use the cloud.

1. In HACS or Marketplace, open **Custom repositories** and add `https://github.com/ArrowSK/Pet-Nutrition` under **Integration**. Skip this step if Pet Nutrition is already listed.
2. Open **Pet Nutrition**, download the latest release and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and search for **Pet Nutrition**.
4. Enter the pet’s name, current and target weight in kg, and the dry food’s energy density in kcal per 100 g. Select the bowl mass sensor.
5. Leave the optional consumption and dispensing counters blank unless you have verified that they report cumulative mass with the state class `total_increasing`.

Already downloaded a development build? Choose **0.4.1** in the download or redownload dialog to switch to the tagged version. Keep your existing configuration entry.

For manual installation, copy the folder `custom_components/pet_nutrition` from the [release source archive](https://github.com/ArrowSK/Pet-Nutrition/releases/latest) into the Home Assistant configuration directory under `custom_components/`, then follow steps 2–5 starting with the restart.

## Daily use

| Task | Where to start |
| --- | --- |
| Check the bowl | Open the bowl mass and local food accounting sensors. |
| Log a meal | In **Developer tools → Actions**, run **Pet Nutrition → Add immutable food profile** once per food, then **Log food actually consumed** for each meal. |
| Review calories | Set a daily budget and review the logged subtotal. Dry food, wet food and treats are tracked separately. |
| Weigh your pet | Record a dated measurement to update the 7-day and 30-day trends. The initial setting does not create a weigh-in. |
| Export history | Run **Export daily nutrition CSV** for up to 400 calendar days at a time. |
| Enable alerts | Open the integration options. Choose local notifications and, optionally, a Home Assistant notification entity. |

A drop in bowl mass can reflect eating, spillage or cleaning. Device reports stay separate from logged calories. Missing intake remains unknown. The dry-food equivalent of a partial calorie balance is not a serving recommendation.

## Dashboard

Open **Nutrition → Reports and foods** as an administrator to review daily, weekly and monthly grams and estimated calories, save named foods and download a veterinary report. [Preview the A4 summary page with synthetic data](docs/sample-vet-report.pdf) or see [how reports work](docs/guide.md#reports-and-foods). The detailed PDF includes all three time scales by default. Tracking runs automatically with compatible logs, Home Assistant meal events or a configured consumption counter. Home Assistant installs ReportLab automatically. PDF generation runs locally.

Pet Nutrition adds **Pet Nutrition · [pet name]** to the sidebar when the integration loads. Existing profiles get the dashboard after updating and restarting Home Assistant. Keep the existing entry. No registry export or manual dashboard setup is required.

The five tabs are **Overview**, **Nutrition**, **Weight**, **Health** and **Settings**. Open **Nutrition → Log food and treats** to enter wet food and treats directly. Enter the label kcal per 100 g and grams eaten, then save once.

Version 0.3.0 finds compatible feeder logs, including CATLINK eating events attributed to your pet. Overview shows reported grams, meal count and an estimated subtotal. Check [meal sources and limitations](docs/guide.md#meal-sources) before relying on estimates.

Dashboard graphs use Recorder. CSV history is independent of Recorder retention.

You can edit cards in Home Assistant. Saved layouts take precedence over generated defaults. See the [dashboard guide](docs/guide.md#dashboard) for details.

## Operating modes

- **Observation** records measurements and shows data quality.
- **Advisory** highlights missing records and weight trends for review. It cannot dispense food.
- **Supervised feeding is experimental.** An administrator can authorise one real fixed-button action if independent coverage and schedule checks pass. Standard bowl and feeder counters alone cannot satisfy these checks. Physical delivery and unattended operation have not been validated. Read the [control requirements](docs/guide.md#control-contract) before enabling this mode.

Pet Nutrition never modifies the feeder’s native schedule. If you choose an external notification destination, it may receive the profile title and warning text.

## Support

Include the Pet Nutrition version, Home Assistant version and relevant redacted logs when [opening an issue](https://github.com/ArrowSK/Pet-Nutrition/issues). Keep registry exports and personal data private.

[Changelog](CHANGELOG.md) · [Storage and recovery](docs/guide.md#data-and-recovery) · [Validation](docs/guide.md#alerts-and-validation)
