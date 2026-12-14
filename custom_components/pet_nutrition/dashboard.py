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
OPTIONAL = {
            **{"reported_"+key:"sensor" for key in ("profile_kg","difference_kg","reported_g","events","reported_dry_kcal","combined_estimate_kcal","status")},
            **{kind+"_"+field:"number" for kind in ("wet","treat") for field in ("grams","density")},
            "log_wet":"button","log_treat":"button","consumed_total_entity": "sensor", "dispensed_total_entity": "sensor",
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

    def optional(key):
        return key.startswith(("nutrition_", "weight_", "reported_"))

    def known(key):
        return {"condition": "state", "entity": e[key], "state_not": ["unknown", "unavailable"]}

    def when_any(*keys):
        return [{"condition": "or", "conditions": [known(key) for key in keys]}]

    def tile(key, name, icon):
        card = {"type": "tile", "entity": e[key], "name": name, "icon": icon,
                "tap_action": {"action": "more-info"},
                "icon_tap_action": {"action": "more-info"},
                "grid_options": {"columns": 6, "rows": 1}}
        if optional(key):
            card["visibility"] = [known(key)]
        return card

    def details(title, *items):
        rows = []
        for key, label in items:
            row = {"entity": e[key], "name": label}
            if optional(key):
                row = {"type": "conditional", "conditions": [known(key)], "row": row}
            rows.append(row)
        card = {"type": "entities", "title": title, "show_header_toggle": False,
                "entities": rows}
        if all(optional(key) for key, _ in items):
            card["visibility"] = when_any(*(key for key, _ in items))
        return card

    def note(content):
        return {"type": "markdown", "content": content}

    def missing(key, content):
        return {**note(content), "visibility": [
            {"condition": "state", "entity": e[key], "state": "unknown"}]}

    def history(title, key, hours):
        card = {"type": "history-graph", "title": title, "hours_to_show": hours,
                "entities": [e[key]]}
        if optional(key):
            card["visibility"] = [known("nutrition_average7" if key == "nutrition_logged_kcal_subtotal" else key)]
        return card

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

    def meal_summary():
        if "reported_status" not in e:
            return []
        return [note("""{% set src = '@SOURCE@' %}
{% set t = state_attr(src,'last_event') %}
{% if states(src) in ['read_error','storage_error','unavailable'] %}
**Meal records unavailable.** Check the integration logs before using totals.
{% elif states(src)=='source_unavailable' %}
**Meal sensor unavailable.** Any totals shown cover previously saved reports only.
{% elif t %}
**Last reported meal** · {{ as_timestamp(t) | timestamp_custom('%H:%M', true) }} · {{ state_attr(src,'last_grams') }} g{% if state_attr(src,'last_duration_s') is not none %} · {{ state_attr(src,'last_duration_s') }} s{% endif %}

{% if state_attr(src,'manual_dry_overlap') %}Manual dry food may overlap with feeder events. The two totals are shown separately.{% else %}The estimate uses the configured dry-food energy density. It includes logged wet food and treats. Coverage may be incomplete.{% endif %}
{% elif states(src)=='select_source' %}
Choose a meal event sensor in integration options. Bowl changes alone cannot establish intake.
{% else %}
No matching meal events recorded today. Check the source in Health if meals are missing.
{% endif %}""".replace("@SOURCE@",e["reported_status"]))]

    def weight_cards():
        if "reported_profile_kg" in e:
            return [{**tile("reported_profile_kg","Profile weight","mdi:scale"),
                     "visibility":[known("reported_profile_kg"),{"condition":"state","entity":e["weight_current_kg"],"state":"unknown"}]},
                    tile("weight_current_kg","Last measured","mdi:scale")]
        return [tile("weight_current_kg","Last measured","mdi:scale")]

    def log_cards():
        cards=[]
        for kind,name in (("wet","Wet food"),("treat","Treats")):
            if all(k in e for k in (kind+"_grams",kind+"_density","log_"+kind)):
                cards.append({"type":"entities","title":name,"show_header_toggle":False,
                    "entities":[{"entity":e[kind+"_density"],"name":"Label energy per 100 g"},
                                {"entity":e[kind+"_grams"],"name":"Amount eaten"},
                                {"entity":e["log_"+kind],"name":"Save "+name.lower(),"action_name":"Log now"}]})
        return cards

    overview = view("Overview", "overview", "mdi:paw",
        section(heading("Today", "mdi:calendar-today"),
                tile("bowl_entity", "Food in bowl", "mdi:bowl-mix-outline"),
                tile("advisory_mode", "Mode", "mdi:eye-outline"),
                *[tile(k,name,icon) for k,name,icon in (
                    ("reported_reported_g","Reported eaten","mdi:food"),
                    ("reported_events","Meals reported","mdi:counter"),
                    ("reported_combined_estimate_kcal","Estimated subtotal","mdi:fire")) if k in e],
                tile("nutrition_logged_kcal_subtotal", "Manual subtotal", "mdi:food-apple-outline"),
                tile("nutrition_budget_kcal", "Approved budget", "mdi:target"),
                *meal_summary()),
        section(heading("Weight", "mdi:scale"),
                *weight_cards(),
                tile("target_weight", "Target", "mdi:target"),
                *([tile("reported_difference_kg","Above target (+) / below (−)","mdi:scale-balance")] if "reported_difference_kg" in e else []),
                missing("weight_current_kg","Profile weight has no weigh-in date. Record the next measurement in Weight to start tracking progress."),
                tile("weight_progress_pct", "Progress", "mdi:chart-line"),
                tile("weight_days_since_observation", "Days since weigh-in", "mdi:calendar-clock"),
                nav("Log or review food", "nutrition", "mdi:food-apple"),
                nav("Record weight", "weight", "mdi:scale"),
                tile("advisory_status", "Review status", "mdi:clipboard-check-outline")))
    nutrition = view("Nutrition", "nutrition", "mdi:food-apple-outline",
        section(heading("Food today", "mdi:food"),
                *[tile(k,name,icon) for k,name,icon in (
                    ("reported_reported_g","Reported dry food","mdi:grain"),
                    ("reported_reported_dry_kcal","Estimated dry energy","mdi:fire")) if k in e],
                heading("Manual diary", "mdi:book-open-outline"),
                tile("nutrition_dry", "Dry food", "mdi:grain"),
                tile("nutrition_wet", "Wet food", "mdi:food"),
                tile("nutrition_treat", "Treats", "mdi:cookie-outline"),
                tile("nutrition_logged_kcal_subtotal", "Logged calories", "mdi:fire"),
                missing("nutrition_logged_kcal_subtotal", "No manual entries today. Record wet food and treats below. Avoid duplicating dry food reported by the feeder."),
                nav("Log food and treats", "logging", "mdi:plus-circle-outline")),
        section(heading("Budget and trends", "mdi:chart-line"),
                missing("nutrition_budget_kcal", "No budget set for today. You can still log meals and track calories."),
                *([tile("nutrition_dry_equivalent_g", "Manual balance equivalent", "mdi:calculator"),
                   {**note("Dry equivalent converts the partial calorie balance to grams. It is not a serving size."), "visibility": [known("nutrition_dry_equivalent_g")]}]
                   if "nutrition_dry_equivalent_g" in e else []),
                details("Daily accounting",
                        ("nutrition_budget_kcal", "Approved budget"),
                        ("nutrition_budget_less_logged_kcal", "Budget less manual entries"),
                        ("nutrition_actual_total_kcal", "Actual intake"),
                        ("nutrition_actual_remaining_kcal", "Actual remaining")),
                details("Logged-day averages", ("nutrition_average7", "7 days"),
                        ("nutrition_average30", "30 days")),
                history("Manually logged calories · Recorder history", "nutrition_logged_kcal_subtotal", 168)))
    weight = view("Weight", "weight", "mdi:scale",
        section(heading("Weigh-in", "mdi:scale"),
                *weight_cards(),
                tile("target_weight", "Target", "mdi:target"),
                details("Record a measured weight", ("initial_weight", "Enter weight (kg)")),
                missing("weight_current_kg", "The profile weight has no measurement date. Record the next weigh-in above to start the chart.")),
        section(heading("Progress and trends", "mdi:chart-line"),
                missing("weight_trend_7d_kg_week", "A weekly trend needs measurements on three days spanning at least four days within the last week."),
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
    if "reported_status" in e:
        health_items.append(("reported_status","Meal data source"))
    if "monitoring_alerts" in e:
        health_items.insert(0, ("monitoring_alerts", "Monitoring alerts"))
    health = view("Health", "health", "mdi:heart-pulse",
        section(heading("Review", "mdi:clipboard-check-outline"),
                tile("advisory_status", "Advisory status", "mdi:clipboard-check-outline"),
                note("Check the bowl reading and open any monitoring alerts for details."),
                details("Data quality", *health_items)),
        section(heading("Feeder evidence", "mdi:bowl-mix-outline"),
                history("Bowl mass · not consumption", "bowl_entity", 24),
                note("Counter readings are device-reported evidence. Actual intake and coverage are not yet independently verified.")))
    settings = view("Settings", "settings", "mdi:cog-outline",
        section(heading("Nutrition plan", "mdi:target"),
                details("Owner-entered settings", ("target_weight", "Target weight"),
                        ("dry_energy_density", "Dry energy density")),
                note("Dry energy density is used for feeder estimates. Existing manual meal records keep the density used when logged."),
                tile("advisory_mode", "Operating mode", "mdi:eye-outline"),
                note("Change operating mode in the integration options. Arming is separate and requires an administrator.")),
        section(heading("Food records", "mdi:food-apple-outline"),
                nav("Logging and budget instructions", "logging", "mdi:book-open-outline"),
                note("Food profiles, approved budgets and weight thresholds are entered through Pet Nutrition actions. No default dietary targets are assigned.")))
    logging = view("Food logging", "logging", "mdi:plus-circle-outline",
        section(heading("Record actual consumption", "mdi:food"),
                *([note("Enter kcal per 100 g from the label, then grams eaten. Save once. Grams reset after saving. The label value is retained until changed. These buttons only record meals."), *log_cards()] if log_cards() else []),
                heading("Other foods and dated entries","mdi:calendar-clock"),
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
