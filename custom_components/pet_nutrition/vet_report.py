"""One pass over corrected diary entries, attributed reports and dated weights."""

from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo
from .nutrition import positive


def build_report(nutrition, weight, events, density, timezone, first, last):
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    days = (end - start).days + 1
    if not 1 <= days <= 400:
        raise ValueError("Choose 1 to 400 days.")
    zone = ZoneInfo(timezone)

    def local(stamp):
        return datetime.fromisoformat(stamp).astimezone(zone).date().isoformat()

    rows = {}
    for i in range(days):
        day = (start + timedelta(days=i)).isoformat()
        reports = list(events.get(day, {}).values())
        grams = sum(item["grams"] for item in reports) if reports else None
        rows[day] = dict(
            day=day,
            feeder=grams,
            count=len(reports) or None,
            dry=None,
            wet=None,
            treat=None,
            diary=None,
            dry_kcal=None,
            wet_kcal=None,
            treat_kcal=None,
            weights=[],
            foods={},
            feeder_kcal=grams * density / 100
            if reports and positive(density)
            else None,
        )
    for obs in weight.observations.values():
        day = local(obs["timestamp"])
        if day in rows:
            rows[day]["weights"].append(obs["kg"])
    for meal in nutrition.effective_meals():
        row = rows.get(local(meal["timestamp"]))
        if row is None:
            continue
        profile = nutrition.profiles[meal["profile_id"]]
        kind, grams = profile["food_type"], meal["grams"]
        row[kind] = (row[kind] or 0) + grams
        row["diary"] = (row["diary"] or 0) + grams * profile["kcal_per_100g"] / 100
        row[kind + "_kcal"] = (row[kind + "_kcal"] or 0) + grams * profile[
            "kcal_per_100g"
        ] / 100
        label = f"{profile['name']} ({kind}, {profile['kcal_per_100g']:g} kcal/100 g)"
        row["foods"][label] = row["foods"].get(label, 0) + grams
    for row in rows.values():
        measures = row.pop("weights")
        row["weight"] = median(measures) if measures else None
        row["labels"] = list(row["foods"])
        row["foods"] = " · ".join(
            f"{name} — {g:g} g" for name, g in row["foods"].items()
        )
        row["overlap"] = row["feeder"] is not None and (row["dry"] or 0) > 0
        row["estimate"] = None
        if row["feeder"] is None:
            row["estimate"] = row["diary"]
        elif not row["overlap"] and row["feeder_kcal"] is not None:
            row["estimate"] = row["feeder_kcal"] + (row["diary"] or 0)
    return dict(
        rows=list(rows.values()),
        density=density,
        timezone=timezone,
        target=weight.target_kg,
        profiles=list(nutrition.profiles.values()),
    )
