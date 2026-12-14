"""Recorder-independent daily evidence and CSV reporting."""
import csv
import io
from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo
from .ledger import utc_stamp

FIELDS = ("day", "logged_dry_g", "logged_wet_g", "logged_treat_g",
          "logged_kcal_subtotal", "budget_kcal", "actual_total_kcal",
          "reported_consumed_g", "reported_dispensed_g", "unallocated_consumed_g", "unallocated_dispensed_g", "uncertain_events",
          "evidence_samples", "weight_median_kg", "weight_observations",
          "complete","meal_event_g","meal_event_count","meal_duration_s")


def daily_report(nutrition, weight, evidence, start, end, tz, meals=None):
    """Include explicit unknowns and empty days; maximum 400 days per export."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    count = (last-first).days + 1
    if not 1 <= count <= 400:
        raise ValueError("Choose a range of 1–400 days")
    zone = ZoneInfo(tz)
    def local_day(stamp):
        return datetime.fromisoformat(utc_stamp(stamp)).astimezone(zone).date().isoformat()
    events, weights = {}, {}
    for item in evidence:
        events.setdefault(local_day(item["timestamp"]), []).append(item)
    for item in weight.observations.values():
        weights.setdefault(local_day(item["timestamp"]), []).append(item["kg"])
    for offset in range(count):
        day = (first+timedelta(days=offset)).isoformat()
        day_events = events.get(day, [])
        data = nutrition.daily(day, tz, day_events)
        measures = weights.get(day, [])
        rows = list((meals or {}).get(day,{}).values())
        yield dict(meal_event_g=sum(r["grams"] for r in rows) if rows else None,
                   meal_event_count=len(rows) if rows else None,
                   meal_duration_s=sum(r["seconds"] for r in rows) if rows and all(r["seconds"] is not None for r in rows) else None,
                   day=day, logged_dry_g=data["logged_grams"]["dry"],
                   logged_wet_g=data["logged_grams"]["wet"],
                   logged_treat_g=data["logged_grams"]["treat"],
                   logged_kcal_subtotal=data["logged_kcal_subtotal"],
                   budget_kcal=data["budget_kcal"], actual_total_kcal=None,
                   reported_consumed_g=data["device_reported_grams"]["consumed_reported"],
                   reported_dispensed_g=data["device_reported_grams"]["dispensed_reported"],
                   uncertain_events=data["uncertain_events"] if day_events else None,
                   unallocated_consumed_g=data["unallocated"]["unallocated_consumed"],
                   unallocated_dispensed_g=data["unallocated"]["unallocated_dispensed"],
                   evidence_samples=data["evidence_samples"], weight_median_kg=median(measures) if measures else None,
                   weight_observations=len(measures), complete=False)


def csv_report(nutrition, weight, evidence, start, end, tz, meals=None):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(daily_report(nutrition, weight, evidence, start, end, tz, meals))
    return stream.getvalue()
