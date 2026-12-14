"""Native Lovelace dashboard builder. No installation or service dispatch."""
import re

REQUIRED = {
    "bowl_entity": "sensor",
    "initial_weight": "number",
    "target_weight": "number",
    "dry_energy_density": "number",
    **{f"nutrition_{key}": "sensor" for key in (
        "logged_kcal_subtotal", "budget_kcal", "budget_less_logged_kcal",
        "actual_total_kcal", "actual_remaining_kcal", "dry", "wet", "treat",
        "average7", "average30")},
    **{f"weight_{key}": "sensor" for key in (
        "current_kg", "remaining_kg", "progress_pct", "weight_change_pct",
        "trend_7d_kg_week", "trend_30d_kg_week", "trend_7d_loss_pct_week",
        "trend_30d_loss_pct_week", "days_since_observation", "linear_target_date",
        "rapid_loss_flag")},
    "advisory_mode": "sensor", "advisory_status": "sensor",
}
OPTIONAL = {"consumed_total_entity": "sensor", "dispensed_total_entity": "sensor",
            "monitoring_alerts": "sensor", "local_accounting": "sensor",
            "nutrition_dry_equivalent_g": "sensor", "control_status": "sensor"}
ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def resolve_entities(registry_rows, entry_id):
    """Resolve actual IDs by registry identity, never by guessed friendly name."""
    result = {}
    prefix = f"{entry_id}_"
    for row in registry_rows:
        if row.get("config_entry_id") != entry_id or row.get("platform") != "pet_nutrition":
            continue
        uid = row.get("unique_id")
        if not isinstance(uid, str) or not uid.startswith(prefix):
            continue
        suffix = uid[len(prefix):]
        if suffix not in REQUIRED and suffix not in OPTIONAL:
            continue
        if row.get("disabled_by") is not None:
            continue
        if suffix in result:
            raise ValueError(f"Duplicate registry identity: {suffix}")
        result[suffix] = row["entity_id"]
    validate_entities(result)
    return result


def validate_entities(entities):
    missing = sorted(REQUIRED.keys() - entities.keys())
    if missing:
        raise ValueError("Missing or disabled dashboard entities: " + ", ".join(missing))
    seen = set()
    for key, value in entities.items():
        domain = (REQUIRED | OPTIONAL).get(key)
        if (domain is None or not isinstance(value, str) or not ENTITY_ID.fullmatch(value)
                or value.split(".")[0] != domain or value in seen):
            raise ValueError(f"Invalid dashboard entity mapping: {key}")
        seen.add(value)


def build_dashboard(entities, *, title="Pet Nutrition", include_control_preview=False):
    validate_entities(entities)
    e = entities

    def heading(text, icon):
        return {"type": "heading", "heading": text, "icon": icon}

    def tile(key, name, icon):
        return {"type": "tile", "entity": e[key], "name": name, "icon": icon,
                "tap_action": {"action": "more-info"},
                "icon_tap_action": {"action": "more-info"},
                "grid_options": {"columns": 6, "rows": 1}}

    def details(title, *items):
        return {"type": "entities", "title": title, "show_header_toggle": False,
                "entities": [{"entity": e[key], "name": label} for key, label in items]}

    def note(content):
        return {"type": "markdown", "content": content}

    def history(title, key, hours):
        return {"type": "history-graph", "title": title, "hours_to_show": hours,
                "entities": [e[key]]}

    def section(*cards):
        return {"type": "grid", "cards": list(cards)}

    def view(title, path, icon, *sections):
        return {"title": title, "path": path, "icon": icon, "type": "sections",
                "max_columns": 2, "sections": list(sections)}

    def nav(name, path, icon):
        # Relative path keeps a user-selected dashboard URL independent of this builder.
        return {"type": "button", "name": name, "icon": icon, "show_state": False,
                "tap_action": {"action": "navigate", "navigation_path": path},
                "grid_options": {"columns": 6, "rows": 2}}

    overview = view("Overview", "overview", "mdi:paw",
        section(heading("Today", "mdi:calendar-today"),
                tile("nutrition_logged_kcal_subtotal", "Logged intake", "mdi:food-apple-outline"),
                tile("nutrition_budget_kcal", "Approved budget", "mdi:target"),
                tile("bowl_entity", "Food in bowl", "mdi:bowl-mix-outline"),
                tile("advisory_mode", "Mode", "mdi:eye-outline"),
                note("Logged intake is partial. Unknown readings are not zero. Food in the bowl is not proof of consumption.")),
        section(heading("Weight", "mdi:scale"),
                tile("weight_current_kg", "Last measured", "mdi:scale"),
                tile("target_weight", "Target", "mdi:target"),
                tile("weight_progress_pct", "Progress", "mdi:chart-line"),
                tile("weight_days_since_observation", "Days since weigh-in", "mdi:calendar-clock"),
                nav("Log or review food", "nutrition", "mdi:food-apple"),
                nav("Record weight", "weight", "mdi:scale"),
                tile("advisory_status", "Review status", "mdi:clipboard-check-outline")))
    nutrition = view("Nutrition", "nutrition", "mdi:food-apple-outline",
        section(heading("Logged food today", "mdi:food"),
                tile("nutrition_dry", "Dry food", "mdi:grain"),
                tile("nutrition_wet", "Wet food", "mdi:food"),
                tile("nutrition_treat", "Treats", "mdi:cookie-outline"),
                tile("nutrition_logged_kcal_subtotal", "Logged calories", "mdi:fire"),
                note("Record actual food consumed, not the amount offered. Unlogged meals are not counted."),
                nav("Food logging instructions", "logging", "mdi:plus-circle-outline")),
        section(heading("Budget and trends", "mdi:chart-line"),
                *([tile("nutrition_dry_equivalent_g", "Partial dry equivalent", "mdi:calculator"),
                   note("This converts the logged calorie balance to grams. Unlogged intake is unknown. Do not use this value as a serving.")]
                   if "nutrition_dry_equivalent_g" in e else []),
                details("Daily accounting",
                        ("nutrition_budget_kcal", "Approved budget"),
                        ("nutrition_budget_less_logged_kcal", "Budget less logged (partial)"),
                        ("nutrition_actual_total_kcal", "Actual intake"),
                        ("nutrition_actual_remaining_kcal", "Actual remaining")),
                details("Logged-day averages", ("nutrition_average7", "7 days"),
                        ("nutrition_average30", "30 days")),
                history("Logged intake over time · Recorder history", "nutrition_logged_kcal_subtotal", 168)))
    weight = view("Weight", "weight", "mdi:scale",
        section(heading("Weigh-in", "mdi:scale"),
                tile("weight_current_kg", "Last measured", "mdi:scale"),
                tile("target_weight", "Target", "mdi:target"),
                details("Record a measured weight", ("initial_weight", "Enter weight (kg)")),
                note("Enter a new value only after an actual weigh-in. A restored number is not a new measurement.")),
        section(heading("Progress and trends", "mdi:chart-line"),
                history("Measured weight · Recorder history", "weight_current_kg", 720),
                details("Progress", ("weight_remaining_kg", "Difference to target"),
                        ("weight_progress_pct", "Progress since first weigh-in"),
                        ("weight_weight_change_pct", "Weight change")),
                details("Trend", ("weight_trend_7d_kg_week", "7-day trend"),
                        ("weight_trend_30d_kg_week", "30-day trend"),
                        ("weight_trend_7d_loss_pct_week", "7-day loss rate"),
                        ("weight_trend_30d_loss_pct_week", "30-day loss rate"),
                        ("weight_linear_target_date", "Linear estimate, not a prediction"))))
    health_items = [("bowl_entity", "Bowl reading"),
                    ("weight_days_since_observation", "Days since weigh-in"),
                    ("weight_rapid_loss_flag", "Weight threshold status"),
                    ("nutrition_actual_total_kcal", "Actual intake")]
    for key, label in (("consumed_total_entity", "Configured consumption counter"),
                       ("dispensed_total_entity", "Configured dispensing counter")):
        if key in e:
            health_items.append((key, label))
    for key, label in (("local_accounting", "Local movements and gaps"),
                       ("control_status", "Supervised feeding")):
        if key in e:
            health_items.append((key, label))
    if "monitoring_alerts" in e:
        health_items.insert(0, ("monitoring_alerts", "Monitoring alerts"))
    health = view("Health", "health", "mdi:heart-pulse",
        section(heading("Review", "mdi:clipboard-check-outline"),
                tile("advisory_status", "Advisory status", "mdi:clipboard-check-outline"),
                note("Open Advisory status for review reasons. Missing information is not reassurance."),
                details("Data quality", *health_items)),
        section(heading("Feeder evidence", "mdi:bowl-mix-outline"),
                history("Bowl mass · not consumption", "bowl_entity", 24),
                note("Counter readings are device-reported evidence. Actual intake and coverage are not yet independently verified.")))
    settings = view("Settings", "settings", "mdi:cog-outline",
        section(heading("Nutrition plan", "mdi:target"),
                details("Owner-entered settings", ("target_weight", "Target weight"),
                        ("dry_energy_density", "Dry energy density")),
                note("The legacy energy-density setting does not automatically alter historical food profiles or calorie totals."),
                tile("advisory_mode", "Operating mode", "mdi:eye-outline"),
                note("Change operating mode in the integration options. Arming is separate and requires an administrator.")),
        section(heading("Food records", "mdi:food-apple-outline"),
                nav("Logging and budget instructions", "logging", "mdi:book-open-outline"),
                note("Food profiles, approved budgets and weight thresholds are entered through Pet Nutrition actions. No default dietary targets are assigned.")))
    logging = view("Food logging", "logging", "mdi:plus-circle-outline",
        section(heading("Record actual consumption", "mdi:food"),
                note("**1.** In Home Assistant Developer tools → Actions, select Pet Nutrition: Add immutable food profile. Enter the label energy density.\n\n"
                     "**2.** Select Pet Nutrition: Log food actually consumed. Choose the correct pet entry and profile ID; enter measured grams, a unique meal ID and an ISO timestamp with offset.\n\n"
                     "**3.** Review the Nutrition view. Duplicate identical meal IDs are ignored; conflicting records are rejected."),
                note("To set an approved budget, use Pet Nutrition: Set owner-approved daily calorie budget. Enter the local date and approved kcal. No amount is suggested automatically."),
                nav("Back to nutrition", "nutrition", "mdi:arrow-left")))
    logging["subview"] = True
    views = [overview, nutrition, weight, health, settings, logging]
    if include_control_preview and "control_status" in e:
        views.append(view("Controlled Feeding", "controlled-feeding", "mdi:bowl-mix-outline",
            section(heading("Supervised feeding", "mdi:shield-check-outline"),
                    tile("control_status", "Current status", "mdi:shield-check-outline"),
                    tile("bowl_entity", "Bowl mass", "mdi:bowl-mix-outline"),
                    note("Open status for approval, device health, allocation and pending request IDs. Verify every attempt independently. Only an administrator can authorise one attempt."))))
    elif include_control_preview:
        control = view("Controlled Feeding", "controlled-feeding", "mdi:bowl-mix-outline",
            section(heading("Control status", "mdi:shield-check-outline"),
                    note("**Development preview · not connected**\\n\\nSupplemental dispensing is unavailable. The independent feeder schedule is not changed by this dashboard."),
                    tile("bowl_entity", "Current bowl mass", "mdi:bowl-mix-outline"),
                    tile("advisory_mode", "Current integration mode", "mdi:eye-outline"),
                    note("**Native fallback:** not verified here.\\n\\n**Arming:** unavailable. No feeding command is exposed."),
                    nav("Feeding setup", "feeding-setup", "mdi:cog-outline")),
            section(heading("Daily allocation", "mdi:chart-donut"),
                    note("Native baseline: unknown\\n\\nApproved daily ceiling: unknown\\n\\nSupplemental allowance: unknown\\n\\nNo numerical defaults are assigned."),
                    heading("Command history", "mdi:history"),
                    note("The controlled-feeding journal is not connected. No command history or physical delivery can be inferred."),
                    nav("Safety and notifications", "feeding-safety", "mdi:shield-alert-outline")))
        setup = view("Feeding setup", "feeding-setup", "mdi:cog-outline",
            section(heading("Approved feeding plan", "mdi:target"),
                    note("The future configuration requires explicit feeder identity, approved daily dry-food ceiling, independent baseline portions, measured portion upper mass, refill threshold and bowl capacity. No values are inferred."),
                    heading("Independent fallback", "mdi:calendar-clock"),
                    note("Verify native Scheduled mode, daily meals, timezone, bowl protection and offline execution. Record approval against the exact schedule. The integration does not edit the native schedule."),
                    note("Configuration and arming controls are unavailable until runtime validation is complete."),
                    nav("Back to Controlled Feeding", "controlled-feeding", "mdi:arrow-left")))
        safety = view("Feeding safety", "feeding-safety", "mdi:shield-alert-outline",
            section(heading("Safety and recovery", "mdi:shield-check-outline"),
                    note("Uncertain commands block further supplemental feeding. Verify physical delivery independently; never retry automatically. Restart requires explicit rearming."),
                    heading("Notification destinations", "mdi:bell-outline"),
                    note("Local HA, Companion App and Telegram are planned opt-in destinations. Independent watchdog delivery requires a separate process. No destination is configured by this preview."),
                    nav("Back to Controlled Feeding", "controlled-feeding", "mdi:arrow-left")))
        setup["subview"] = safety["subview"] = True
        views.extend([control, setup, safety])
    return {"title": title, "views": views}
