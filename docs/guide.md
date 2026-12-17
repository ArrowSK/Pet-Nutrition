# Pet Nutrition 0.4.1

This guide covers monitoring and advisory use. Supervised feeding is experimental.
No live feeder or unattended operation has been certified. Use observation first.
Back up the existing configuration and history before upgrading.

## Meal sources

Pet Nutrition looks for a unique event sensor on the bowl device and a separate kg weight sensor on a device named for the pet under the same integration entry. Select sensors in integration options if discovery is ambiguous. A profile weight or configured initial weight provides a reference until the first dated weigh-in. Only dated measurements contribute to trends.

Leave the meal override empty for automatic discovery on the bowl device. If several sources match, choose one in options. For CATLINK select **Last log**. The numeric intake display is unsuitable as a meal log.

- CATLINK EAT sessions use a matching pet, stable ID, timestamp and explicit g or oz. The latest event timestamp wins, with longer duration breaking ties. A revised session can move across midnight.
- Generic sensors can supply a `meal_events` list with `type: meal`, stable id, pet, timestamp with offset, grams and optional duration_s. IDs are unique per local day. Home Assistant event entities can use `event_type` of `meal`, `eating` or `food_consumed`, pet and grams. The event state supplies the timestamp and default ID. Both generic formats also accept mass and unit (g, kg, mg, lb or oz) instead of grams.
- For a dedicated feeder without attributed events, configure a verified cumulative consumed mass sensor during setup or reconfiguration. Only positive same-day increments count. Reports use these on days without matched events and leave meal counts blank. A shared counter cannot identify individual pets. Dispensing, counter resets and bowl changes never count as meals.

Check **Health** for source status. On startup, the integration checks up to 30 days of available Recorder snapshots and listens for live updates. Recorder exclusions, short retention and offline periods can leave gaps. Saved meals are retained for approximately 400 days. Source deletions do not erase history.

Estimates assume all attributed feeder meals are dry food at the current configured energy density. **Nutrition → Log food and treats** records a manual meal now. Enter the label kcal per 100 g and amount eaten in grams. Saving clears the amount and keeps the label value. These controls are shared across users. Check both fields before saving. For older meals use the dated action.

The estimated subtotal adds manual wet food and treats to feeder estimates. Logging dry food on the same day suppresses that combined figure to avoid overlap. Manual totals and budget calculations stay separate from feeder estimates. Reports alone never authorise feeding. CSV exports include reported grams, event counts and duration.

## Reports and foods

As a Home Assistant administrator, open **Nutrition → Reports and foods**. The report opens on the last 30 local dates, including today. Select 7, 30, 90 or 365 days, or set both dates and refresh. The limit is 400 inclusive dates. Weeks start on Monday. Month and week boundaries are clipped to the selected range.

**Download PDF** creates an A4 summary for a veterinary visit. The default appendix includes monthly, weekly and daily grams and estimated kcal, plus diary foods. Clear the checkbox for the summary alone. **Open PDF to print** opens the same document in a browser PDF viewer where supported. The grouping selector changes the screen table. The PDF always uses daily charts for the selected dates. CSV is available for spreadsheet analysis. Files contain personal pet records. Only the static panel code is served as a frontend asset. The new report endpoint requires an authenticated administrator. The dashboard and existing diary actions retain their original permissions.

Days with any food records count toward coverage. Partial days are included. Unknown dates remain blank. Calorie averages use dates with a usable estimate. Days with dry food from both sources are excluded from calorie totals and averages. Their grams remain in separate columns. The feeder uses the current dry energy setting across the whole period. Recorded diary foods retain their label values. The daily median uses only dated weigh-ins. Short Recorder retention can leave early dates empty.

**Log food → Saved foods** opens the picker. Add a food once using its name, type and label kcal per 100 g. Select it, enter grams eaten, check the preview and log once. This records a meal now. The quick wet food and treat forms remain available. No name is inferred from old records. Adding a product does not associate it with the feeder or change the feeder density. Avoid logging a feeder meal a second time.

Home Assistant installs the pinned ReportLab dependency. The JavaScript panel and subsetted Roboto fonts ship with the integration. No separate card or external file host is needed. The report link is added at runtime to matching **Feeder today** and **Wet food and treats** sections. For a customised dashboard without those headings, append `-reports` to its root path, for example `/pet-nutrition-luna-reports`. Restore the original integration version to roll back. Keep the pet entry and avoid saving report links into older layouts.

## Dashboard

The integration registers one native Lovelace sidebar dashboard per loaded pet profile. After updating, restart Home Assistant. Existing profiles are discovered automatically. For a pet named Luna the default URL is `/pet-nutrition-luna/overview`. If that route is occupied the integration appends the entry ID to the dashboard path. Existing dashboards are left alone.

The dashboard is visible to household users with sidebar access. You can hide it in your sidebar preferences. The integration owns the sidebar name and route. Home Assistant stores your card and view edits separately for each entry. Unloading the entry removes the runtime panel and keeps its edits for the next load. Keep the same entry when upgrading.

Generated layouts resolve current entity IDs at setup. After you save a custom layout, it remains yours to maintain, including any renamed entity references. If the panel is missing, check sidebar visibility, enabled Pet Nutrition entities and integration logs. Dashboard errors do not stop monitoring.

### Optional offline copy

For a separate manual copy only, use the full release source on a computer with Python 3.11 or later. HACS installs the integration only. Use a private, read-only copy of the Home Assistant entity registry or a JSON array containing the registry rows for this profile. Keep the registry local. Never edit the original.

From the source root, substitute the actual configuration entry ID and run

```bash
python3 scripts/render_dashboard.py --registry entities.json --entry-id YOUR_ENTRY_ID --output pet-nutrition.yaml
```

The script maps unique IDs to the current entity IDs and refuses to overwrite an existing file. Create a separate empty dashboard in Home Assistant, open its raw configuration editor and paste the generated content. The JSON syntax is valid YAML. Save and review the five views. Keep existing dashboards intact.

## Data and recovery

- Configure mass in supported units. A cumulative counter must be a validated
  total_increasing mass source. A quiet same-day counter can advance after hours.
  Invalid samples, resets and restarts break continuity. A cross-midnight increase
  appears in the unallocated column on the date of detection. Neither daily total
  receives the increase. Bowl changes remain uncertain. Historical raw events
  already classified by earlier versions cannot be reliably reinterpreted.
- New observation events are batched every 60 seconds and drained at normal unload.
  Abrupt power loss can discard uncommitted samples, including any delayed flush.
  The most recent 128–256 events are retained after compaction. Prior events become
  local daily sums, gap and sample counts. This intentionally drops older raw detail.
  Corrections, weigh-ins and the command journal are separate from raw sensor retention.
- Closed months are saved before the hot checkpoint refers to them. Digest mismatches
  prevent loading. A changed timezone requires migration. Save operations request
  atomic replacement and verify the result through a fresh HA reader. This cannot
  guarantee survival of physical media failure. Restore the complete matching backup
  if data is missing. Do not clear the journal to bypass a pending command.
- Export up to 400 inclusive dates per CSV. Dashboard history graphs depend on Recorder.
  The partial dry equivalent uses the configured energy per 100 g and the balance
  after logged calories. It is neither verified intake nor an instruction to feed.

## Control contract

Observation is the default. Advisory is read-only. Supervised control permits one
attempt on the next five-minute evaluation, expiring after ten minutes. Restart,
reload, cancellation or a failed check disarms it. No missed opportunities are replayed.
No independent schedule is written or disabled. No adaptive diet change is made.

A saved plan requires an independent adequate native schedule, recorded offline test,
expiry, calibrated upper mass, portion and bowl limits. Only an explicitly reviewed
fixed-quantity button bound to the same device and registry entry is executable.
Quantity actions remain drafts. Re-save older drafts to bind the registry identity.
A native limit and independently refreshed schedule readback are required to arm.
Manual declarations remain useful for monitoring and cannot substitute for readback.

Enable notifications and configure a separate local HA coverage sensor only if it can
independently establish every input below. Ordinary bowl and feeder counters cannot
supply that proof. There is no bundled hardware-specific coverage provider. Do not
use constant attributes or a template that simply echoes the plan.

The sensor state must be `verified`. Its attributes must include

- `plan_id` from the status entity, `device_id` from the registry, local ISO `day`
  and a fresh offset-aware measurement `timestamp`.
- `schedule` with its own fresh timestamp, device_id, mode Scheduled, enabled true,
  IANA timezone, positive integer scheduled_limit and slots. Each slot contains
  time HH:MM, whole portions, enabled boolean and repeat string 1,2,3,4,5,6,7.
- Strict boolean evidence for all_additions_covered, continuous, non_dry_logs_complete,
  healthy and supervision_completed. Cover manual additions and other controllers.
- Non-negative external_extra_grams_upper and integer external_extra_portions_upper.
  Bound all dry additions outside the approved native schedule and this journal.
  Unsure sources should report unavailable. The integration reserves the complete
  native baseline and all attempted commands. Overlap with manual entries can
  conservatively reduce available supplements.

A current weight trend below the configured loss threshold and an owner-approved
budget for the local day are required. The smaller of the dry ceiling and calorie
balance converted to dry mass bounds the plan. Wet food and treats reduce headroom.
Conflicts block extras and leave baseline meals unchanged.

An authenticated HA administrator must confirm each arm request while present.
Use disarm_control to cancel before evaluation. Dispatch checks the evidence again
after persisting a reservation. An in-flight physical action cannot be recalled.
Use reconcile_control with the pending ID and independent evidence of the outcome.
Acknowledgement is not confirmation. Reconciliation never releases that day's
reservation or arms another attempt. The two-minute native meal guard does not
eliminate races with other apps, physical actions or delayed feeder execution.

## Alerts and validation

Alerts default off. Enabling them uses the HA notification drawer. An optional
notify entity receives selected messages including the entry title and incident
description. It may forward those data outside HA. Service acceptance cannot prove
human receipt. No HA-hosted code can report a total HA outage on its own.
Separate external watchdog deployment is outside this release.

Run the standalone suite and isolated HA tests from the workflows. For the target
Core smoke test install Home Assistant 2026.12.1 in a fresh Python 3.14 environment
and run `python scripts/ha_smoke.py`. This checks setup, migration, services, options,
registry mapping, dashboard generation, reload and unload using a temporary directory.
It does not check browser rendering, calibrated mass accuracy, real button semantics,
notification receipt or physical fallback. Verify those separately under supervision.

Before installation preserve config entries, registry, integration code and every
pet_nutrition store together. Rehearse on an isolated copy. Roll back using that
matching set, retaining post-backup evidence separately. Older versions do not read
the new archives. Never downgrade only the component after compaction.
