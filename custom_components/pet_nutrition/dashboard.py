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


TODAY = """{% set src = '@reported_status@' %}
{% set status = states(src) %}
{% set t = state_attr(src,'last_event') %}
{% set kcal = states('@reported_combined_estimate_kcal@') %}
{% set manual = states('@nutrition_logged_kcal_subtotal@') %}
{% set count = states('@reported_events@') %}
{% if status in ['storage_error','read_error','unknown','unavailable'] %}
### Meal history unavailable

Check the meal sensor in Health before using totals.
{% elif state_attr(src,'manual_dry_overlap') %}
### Check dry food entries

A diary entry may duplicate a feeder meal. See Nutrition for separate totals.
{% elif is_number(kcal) %}
# {{ kcal|float|round(0)|int }} kcal

Estimated today · {% if state_attr(src,'intake_source') == 'counter' %}Consumption counter{% else %}{{ count if is_number(count) else '—' }} feeder {{ 'meal' if count == '1' else 'meals' }}{% endif %}{{ ' + diary' if is_number(manual) else '' }}
{% elif is_number(manual) %}
# {{ manual|float|round(0)|int }} kcal

Diary only · No feeder estimate
{% else %}
### No matching meal reports today
{% endif %}
{% if status == 'invalid_source' %}

**Check the meal sensor.** In integration options, clear the override or select CATLINK Last log. Numeric totals contain no meal events.
{% elif status == 'source_unavailable' %}

**Meal sensor offline.** Reports may be incomplete.
{% elif status == 'select_source' %}

Choose a meal sensor in Pet Nutrition options.
{% elif t %}

**Last feeder meal** · {{ as_timestamp(t) | timestamp_custom('%H:%M',true) }} · {{ '%g'|format(state_attr(src,'last_grams')|float) }} g{% if state_attr(src,'last_duration_s') is not none %} · {{ state_attr(src,'last_duration_s') }} s{% endif %}
{% endif %}"""

WEIGHT = """{% set measured = states('@weight_current_kg@') %}
{% set value = measured if is_number(measured) else states('@reported_profile_kg@') %}
{% set goal = states('@target_weight@') %}
{% if is_number(value) %}
# {{ '%g'|format(value|float) }} kg

{{ 'Last weigh-in' if is_number(measured) else 'Profile weight' }}{% if is_number(goal) %} · Target {{ '%g'|format(goal|float) }} kg{% endif %}
{% if is_number(goal) %}
{% set diff = (value|float - goal|float)|round(3) %}

**{{ ('%g'|format(diff|abs) ~ ' kg ' ~ ('above' if diff>0 else 'below') ~ ' target') if diff else 'At target' }}**{% if not is_number(measured) %} · No dated weigh-in{% endif %}
{% endif %}
{% else %}
### No weight recorded

Enter a measurement in Weight.
{% endif %}"""

ALERTS = """{% set alerts = state_attr('@monitoring_alerts@','alerts') %}
{% if alerts is mapping and alerts %}
{% for key, alert in alerts.items() %}
- {{ {'weight_stale':'Record a recent weigh-in to track progress.', 'unreconciled':'Some bowl changes are unexplained. They are excluded from meals.'}.get(key,alert.message) }}
{% endfor %}
{% elif is_state('@monitoring_alerts@','0') %}
No active alerts.
{% else %}
Monitoring status unavailable.
{% endif %}"""

ENERGY = """{% if state_attr('@reported_status@','manual_dry_overlap') %}**Possible duplicate.** Check manual dry food against feeder reports. Totals stay separate.{% else %}The estimate uses {{ '%g'|format(states('@dry_energy_density@')|float) if is_number(states('@dry_energy_density@')) else '—' }} kcal per 100 g of dry food. Only reported meals count. Logging wet food or treats adds them to the subtotal.{% endif %}"""

STATUS = """**Mode** · {{ states('@advisory_mode@')|replace('_',' ')|capitalize }}

{% if not is_state("@advisory_status@","observation_only") %}**Review** · {{ states('@advisory_status@')|replace('_',' ')|capitalize }}

{% endif %}**Meal history** · {{ {'consumption_counter':'Consumption counter','recorder_checked':'Recorder checked','live_only':'Live reports only','source_unavailable':'Sensor offline','select_source':'Choose a sensor','invalid_source':'Expected a meal log. Check integration options.'}.get(states('@reported_status@'),states('@reported_status@')|replace('_',' ')|capitalize) }}"""

TECH = """<details><summary>Technical details</summary>

Bowl accounting · {{ states('@local_accounting@')|replace('_',' ')|capitalize }}

Meal sensor · {{ state_attr('@reported_status@','event_source') or 'None selected' }}

</details>"""

MODE = """**{{ states('@advisory_mode@')|replace('_',' ')|capitalize }}**{% if is_state('@advisory_mode@','observation') %} · Monitoring only{% endif %}"""

BUDGET = """**Daily budget**

In Developer tools → Actions, choose Pet Nutrition: Set owner-approved daily calorie budget. Enter the local date and approved kcal. No amount is suggested automatically."""

HELP = """<details><summary>Food profiles and past meals</summary>

**1.** In Home Assistant Developer tools → Actions, select Pet Nutrition: Add immutable food profile. Enter the label energy density.

**2.** Select Pet Nutrition: Log food actually consumed. Choose the correct pet entry and profile ID; enter measured grams, a unique meal ID and an ISO timestamp with offset.

**3.** Review the Nutrition view. Duplicate identical meal IDs are ignored; conflicting records are rejected.

</details>"""

PREVIEW = """{% set g = states('@KIND_grams@')|float(0) %}{% set d = states('@KIND_density@')|float(0) %}{% if d > 0 %}**LABEL** · {{ '%g'|format(g) }} g × {{ '%g'|format(d) }} kcal / 100 g ≈ **{{ (g*d/100)|round(1) }} kcal**{% else %}Enter the label energy to calculate calories.{% endif %}"""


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

    def tile(key, name, icon, color=None, columns=6):
        card = {"type": "tile", "entity": e[key], "name": name, "icon": icon,
                "tap_action": {"action": "more-info"},
                "icon_tap_action": {"action": "more-info"},
                "grid_options": {"columns": columns, "rows": 1}}
        if color:
            card["color"] = color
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
        # Only validated entity IDs enter Jinja. Pet names stay in plain headings.
        content = re.sub(r"@([a-z0-9_]+)@", lambda m: e[m[1]], content)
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
        return {"type": "grid", "cards": [card for card in cards if card is not None]}

    def view(title, path, icon, *sections):
        return {"title": title, "path": path, "icon": icon, "type": "sections",
                "max_columns": 2, "sections": list(sections)}

    def nav(name, path, icon):
        # Use always-registered sensors for navigation, even before the first log.
        key = {"weight": "weight_current_kg", "logging": "nutrition_logged_kcal_subtotal",
               "nutrition": "nutrition_dry", "health": "advisory_status",
               "settings": "advisory_mode"}.get(path, "bowl_entity")
        action = {"action": "navigate", "navigation_path": path}
        return {"type": "tile", "entity": e[key], "name": name, "icon": icon,
                "color": "teal" if path in ("weight", "logging") else "primary",
                "hide_state": True, "tap_action": action, "icon_tap_action": action.copy(),
                "grid_options": {"columns": 6, "rows": 1}}

    def log_cards():
        for kind, label in (("wet","Wet food"), ("treat","Treats")):
            grams, density, button = kind+"_grams", kind+"_density", "log_"+kind
            if not all(key in e for key in (grams,density,button)):
                continue
            yield {"type":"entities", "title":label, "show_header_toggle":False,
                   "entities":[{"entity":e[density],"name":"Energy","icon":"mdi:fire"},
                               {"entity":e[grams],"name":"Eaten","icon":"mdi:scale"},
                               {"entity":e[button],"name":"Save "+label.lower()}]}
            yield {**note(PREVIEW.replace("KIND",kind).replace("LABEL",label)),
                   "visibility":[{"condition":"numeric_state","entity":e[grams],"above":0}]}

    def weight_summary():
        if "reported_profile_kg" in e:
            return note(WEIGHT)
        return note(WEIGHT.replace("states('@reported_profile_kg@')", "none"))

    def alert_summary():
        if "monitoring_alerts" not in e:
            return note("Monitoring alerts are disabled.")
        return note(ALERTS)

    def log_food():
        return nav("Log food","logging","mdi:plus-circle-outline")

    def weigh():
        return nav("Weigh in","weight","mdi:scale-bathroom")

    pet = title.removeprefix("Pet Nutrition · ")
    reports = {"reported_status","reported_events","reported_combined_estimate_kcal"} <= e.keys()
    overview = view("Overview", "overview", "mdi:paw",
        section(heading(f"{pet} today" if pet != "Pet Nutrition" else "Today","mdi:paw"),
                note(TODAY) if reports else tile("nutrition_logged_kcal_subtotal","Diary total","mdi:fire"),
                tile("reported_reported_g","Dry food","mdi:food","orange") if "reported_reported_g" in e else None,
                tile("bowl_entity","In bowl","mdi:bowl-mix-outline","blue"),
                log_food(),weigh()),
        section(heading("Weight","mdi:scale"),weight_summary(),
                tile("weight_progress_pct","Progress","mdi:chart-line"),
                tile("weight_days_since_observation","Days since weigh-in","mdi:calendar-clock",columns=12),
                heading("Monitoring","mdi:heart-pulse"),alert_summary(),
                nav("Review data","health","mdi:heart-pulse"),
                nav("Meal details","nutrition","mdi:food-apple-outline")))
    nutrition = view("Nutrition", "nutrition", "mdi:food-apple-outline",
        section(heading("Feeder today","mdi:bowl-mix-outline"),
                tile("reported_reported_g","Dry food","mdi:grain","orange") if "reported_reported_g" in e else None,
                tile("reported_reported_dry_kcal","Dry calories","mdi:fire","orange") if "reported_reported_dry_kcal" in e else None,
                tile("reported_events","Meals","mdi:counter","orange",12) if "reported_events" in e else None,
                {**tile("reported_combined_estimate_kcal","Subtotal","mdi:fire","teal",12),
                 "visibility":[known("reported_combined_estimate_kcal"),known("nutrition_logged_kcal_subtotal")]} if reports else None,
                note(ENERGY) if reports else note("Meal reporting is unavailable. Check the meal sensors in Settings."),
                heading("Food diary","mdi:book-open-outline"),
                tile("nutrition_dry","Dry food","mdi:grain","teal"),
                tile("nutrition_wet","Wet food","mdi:food","teal"),
                tile("nutrition_treat","Treats","mdi:cookie-outline","teal"),
                tile("nutrition_logged_kcal_subtotal","Diary total","mdi:fire","teal"),
                missing("nutrition_logged_kcal_subtotal","No entries today. Log wet food and treats here."),
                log_food(),nav("Today","overview","mdi:paw")),
        section(heading("Daily budget","mdi:target"),
                missing("nutrition_budget_kcal","No budget set for today. See Settings to enter an approved amount."),
                *([tile("nutrition_dry_equivalent_g","Dry equivalent","mdi:calculator",columns=12),
                   {**note("Dry equivalent converts the partial calorie balance to grams. It is not a serving size."),"visibility":[known("nutrition_dry_equivalent_g")]}]
                   if "nutrition_dry_equivalent_g" in e else []),
                details("Daily accounting",
                        ("nutrition_budget_kcal", "Approved budget"),
                        ("nutrition_budget_less_logged_kcal", "Budget less manual entries"),
                        ("nutrition_actual_total_kcal", "Actual intake"),
                        ("nutrition_actual_remaining_kcal", "Actual remaining")),
                details("Logged-day averages", ("nutrition_average7", "7 days"),
                        ("nutrition_average30", "30 days")),
                history("Diary · 7 days","nutrition_logged_kcal_subtotal",168),
                history("Food in bowl · 24 hours","bowl_entity",24)))
    weight = view("Weight","weight","mdi:scale",
        section(heading("Weight","mdi:scale"),weight_summary(),
                heading("New weigh-in","mdi:scale-bathroom"),
                note("Enter the measured weight below. Changing the value saves a weigh-in for today."),
                details("",("initial_weight","Weight")),
                tile("target_weight","Target","mdi:target","blue",12),
                tile("weight_days_since_observation","Days since weigh-in","mdi:calendar-clock","blue",12)),
        section(heading("Progress","mdi:chart-line"),
                missing("weight_trend_7d_kg_week","A weekly trend needs measurements on three days spanning at least four days within the last week."),
                history("Weight · 30 days","weight_current_kg",720),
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
    technical = {"local_accounting","reported_status"} <= e.keys()
    if technical:
        health_items = [item for item in health_items if item[0] != "local_accounting"]
    health = view("Health","health","mdi:heart-pulse",
        section(heading("Monitoring","mdi:heart-pulse"),alert_summary(),
                note(STATUS) if "reported_status" in e else note(MODE),
                weigh(),nav("Settings","settings","mdi:cog-outline")),
        section(heading("Feeder","mdi:bowl-mix-outline"),
                history("Bowl weight · 24 hours","bowl_entity",24),
                note("Food can leave the bowl during cleaning or spills. Only attributed meal reports count toward the estimate."),
                details("Sensor details",*health_items),note(TECH) if technical else None))
    settings = view("Settings","settings","mdi:cog-outline",
        section(heading("Food and weight","mdi:target"),
                details("",("target_weight","Target"),("dry_energy_density","Dry food")),
                note("Use kcal per 100 g from the dry food label. Changing it updates estimates. Saved diary entries keep their original values."),
                heading("Operating mode","mdi:eye-outline"),note(MODE),
                note("Change operating mode in the integration options. Arming is separate and requires an administrator.")),
        section(heading("Diary settings","mdi:book-open-outline"),note(BUDGET),note(HELP),
                log_food(),nav("View diary","nutrition","mdi:book-open-outline")))
    forms = list(log_cards())
    logging = view("Log food","logging","mdi:plus-circle-outline",
        section(heading("Wet food and treats","mdi:food-apple-outline"),
                note("Enter kcal per 100 g from the label, then grams eaten. Saving clears the grams and keeps the label value.") if forms else None,
                *forms,
                note("For missing food types, use the food profile instructions in Settings.") if len(forms)<4 else None,
                nav("View diary","nutrition","mdi:book-open-outline"),nav("Today","overview","mdi:paw")))
    logging.update(subview=True,max_columns=1)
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
