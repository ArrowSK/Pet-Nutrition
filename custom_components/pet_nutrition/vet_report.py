"""One pass over corrected diary entries, attributed reports and dated weights."""

from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo
from .nutrition import positive


def periods(rows, mode):
    """Use the same clipped local calendar periods for display and printing."""
    buckets = {}
    for row in rows:
        day = date.fromisoformat(row["day"])
        if mode == "month":
            key = day.replace(day=1)
        elif mode == "week":
            key = day - timedelta(days=day.weekday())
        else:
            raise ValueError("Invalid period")
        buckets.setdefault(key, []).append(row)
    result = []
    for group in buckets.values():
        values = {
            key: sum(items)
            if (items := [r[key] for r in group if r[key] is not None])
            else None
            for key in ("feeder", "dry", "wet", "treat", "grams", "estimate")
        }
        days = sum(r["estimate"] is not None for r in group)
        result.append(
            dict(
                **values,
                start=group[0]["day"],
                end=group[-1]["day"],
                days=len(group),
                recorded=sum(r["grams"] is not None for r in group),
                included=days,
                avg_g=values["grams"] / sum(r["grams"] is not None for r in group)
                if values["grams"] is not None
                else None,
                avg_kcal=values["estimate"] / days if days else None,
            )
        )
    return result


def build_report(nutrition, weight, events, density, timezone, first, last, evidence=()):
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    days = (end - start).days + 1
    if not 1 <= days <= 400:
        raise ValueError("Choose 1 to 400 days.")
    zone = ZoneInfo(timezone)

    def local(stamp):
        return datetime.fromisoformat(stamp).astimezone(zone).date().isoformat()

    counters = {}
    for item in evidence:
        if item["kind"] not in ("summary", "consumed_reported"):
            continue
        value = item.get("consumed_reported" if item["kind"] == "summary" else "grams")
        if positive(value):
            day = local(item["timestamp"])
            counters[day] = counters.get(day, 0) + value
    rows = {}
    for i in range(days):
        day = (start + timedelta(days=i)).isoformat()
        reports = list(events.get(day, {}).values())
        grams = sum(item["grams"] for item in reports) if reports else counters.get(day)
        rows[day] = dict(
            day=day,
            feeder=grams,
            source="events" if reports else "counter" if grams else None,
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
            if grams is not None and positive(density)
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
        masses = [
            row[k] for k in ("feeder", "dry", "wet", "treat") if row[k] is not None
        ]
        row["grams"] = sum(masses) if masses and not row["overlap"] else None
        row["estimate"] = None
        if row["feeder"] is None:
            row["estimate"] = row["diary"]
        elif not row["overlap"] and row["feeder_kcal"] is not None:
            row["estimate"] = row["feeder_kcal"] + (row["diary"] or 0)
    return dict(
        rows=list(rows.values()),
        periods={mode: periods(rows.values(), mode) for mode in ("week", "month")},
        density=density,
        timezone=timezone,
        target=weight.target_kg,
        profiles=list(nutrition.profiles.values()),
    )
