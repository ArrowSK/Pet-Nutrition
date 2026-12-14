"""Nutrition accounting with explicit provenance and no assumed dietary targets."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from .ledger import valid_mass, utc_stamp

FOOD_TYPES = ("dry", "wet", "treat")


def positive(value):
    return valid_mass(value) and value > 0


class Nutrition:
    """Versioned food profiles, owner logs and budgets, independent of HA."""

    def __init__(self, snapshot=None):
        data = snapshot if snapshot is not None else {
            "schema": 1, "profiles": {}, "meals": {}, "budgets": {}}
        if data.get("schema") not in (1, 2):
            raise ValueError("Unsupported nutrition schema")
        self.profiles = {}
        self.meals = {}
        self.budgets = {}
        self.corrections = {}
        for profile in data["profiles"].values():
            self.add_profile(**profile)
        for meal in data["meals"].values():
            self.log_meal(**meal)
        for day, budget in data["budgets"].items():
            self.set_budget(day, budget)
        for correction in data.get("corrections", {}).values():
            self.correct_meal(**correction)

    def add_profile(self, *, profile_id, name, food_type, kcal_per_100g):
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ValueError("Profile ID required")
        if not isinstance(name, str) or not name.strip() or food_type not in FOOD_TYPES:
            raise ValueError("Invalid food profile")
        if not positive(kcal_per_100g) or kcal_per_100g > 1000:
            raise ValueError("Supply actual energy density in kcal/100 g")
        record = dict(profile_id=profile_id, name=name, food_type=food_type,
                      kcal_per_100g=kcal_per_100g)
        if profile_id in self.profiles and self.profiles[profile_id] != record:
            raise ValueError("Profile immutable; create a new profile ID for changed food")
        self.profiles[profile_id] = record

    def log_meal(self, *, meal_id, profile_id, grams, timestamp):
        if not isinstance(meal_id, str) or not meal_id.strip() or not valid_mass(grams):
            raise ValueError("Invalid meal")
        if profile_id not in self.profiles:
            raise ValueError("Unknown profile")
        record = dict(meal_id=meal_id, profile_id=profile_id, grams=grams,
                      timestamp=utc_stamp(timestamp))
        if meal_id in self.meals and self.meals[meal_id] != record:
            raise ValueError("Conflicting meal ID")
        self.meals[meal_id] = record

    def quick_meal(self, *, kind, amount, density, meal_id, timestamp):
        if kind not in ("wet","treat") or not positive(amount) or not positive(density):
            raise ValueError("Enter the food quantity and energy density")
        profile_id=f"diary_{kind}_{float(density)}"
        self.add_profile(profile_id=profile_id,name=f"{kind.title()} food {density} kcal/100 g",
                        food_type=kind,kcal_per_100g=density)
        self.log_meal(meal_id=meal_id,profile_id=profile_id,grams=amount,timestamp=timestamp)

    def set_budget(self, day, kcal):
        day = date.fromisoformat(day).isoformat()
        if kcal is None:
            self.budgets.pop(day, None)
        elif positive(kcal):
            self.budgets[day] = kcal
        else:
            raise ValueError("Budget must be explicitly supplied and positive")

    def correct_meal(self, *, correction_id, meal_id, grams, reason, timestamp):
        """Append a correction; original meal and food density remain intact."""
        if (not isinstance(correction_id, str) or not correction_id.strip()
                or meal_id not in self.meals or not valid_mass(grams)
                or not isinstance(reason, str) or not reason.strip()):
            raise ValueError("Invalid meal correction")
        record = dict(correction_id=correction_id, meal_id=meal_id, grams=grams,
                      reason=reason, timestamp=utc_stamp(timestamp))
        if correction_id in self.corrections:
            if self.corrections[correction_id] != record:
                raise ValueError("Conflicting correction ID")
            return
        self.corrections[correction_id] = record

    def effective_meals(self):
        latest = {}
        for record in self.corrections.values():
            previous = latest.get(record["meal_id"])
            if previous is None or (datetime.fromisoformat(record["timestamp"]), record["correction_id"]) > (
                    datetime.fromisoformat(previous["timestamp"]), previous["correction_id"]):
                latest[record["meal_id"]] = record
        for meal in self.meals.values():
            correction = latest.get(meal["meal_id"])
            yield {**meal, "grams": correction["grams"]} if correction else meal

    def snapshot(self):
        return {"schema": 2, "corrections": {k: dict(v) for k, v in self.corrections.items()},
                "profiles": {k: dict(v) for k, v in self.profiles.items()},
                "meals": {k: dict(v) for k, v in self.meals.items()},
                "budgets": dict(self.budgets)}

    def daily(self, day, tz, evidence=()):
        """Only explicit meal logs contribute calories; evidence stays separate."""
        day = date.fromisoformat(day).isoformat()
        zone = ZoneInfo(tz)

        def on_day(stamp):
            return datetime.fromisoformat(stamp).astimezone(zone).date().isoformat() == day

        masses = dict.fromkeys(FOOD_TYPES)
        calories = dict.fromkeys(FOOD_TYPES)
        for meal in self.effective_meals():
            if not on_day(meal["timestamp"]):
                continue
            profile = self.profiles[meal["profile_id"]]
            kind = profile["food_type"]
            masses[kind] = (masses[kind] or 0) + meal["grams"]
            calories[kind] = (calories[kind] or 0) + meal["grams"] * profile["kcal_per_100g"] / 100
        reported = {"consumed_reported": None, "dispensed_reported": None}
        gaps = 0
        unallocated = {"unallocated_dispensed": None, "unallocated_consumed": None}
        samples = 0
        for event in evidence:
            if not on_day(event["timestamp"]):
                continue
            samples += event.get("samples", 1)
            if event["kind"] == "summary":
                gaps += event["gaps"]
                for group in (reported, unallocated):
                    for key in group:
                        if event.get(key) is not None:
                            group[key] = (group[key] or 0) + event[key]
            elif event["kind"] in unallocated:
                key = event["kind"]
                unallocated[key] = (unallocated[key] or 0) + event["grams"]
                gaps += 1
            elif event["kind"] in reported:
                key = event["kind"]
                reported[key] = (reported[key] or 0) + event["grams"]
            elif event["kind"] in ("gap", "reset", "unreconciled"):
                gaps += 1
        known = [v for v in calories.values() if v is not None]
        subtotal = sum(known) if known else None
        budget = self.budgets.get(day)
        return {"day": day, "logged_grams": masses, "logged_kcal": calories,
                "logged_kcal_subtotal": subtotal, "budget_kcal": budget,
                "budget_less_logged_kcal": budget - subtotal if budget is not None and subtotal is not None else None,
                "actual_total_kcal": None, "actual_remaining_kcal": None,
                "evidence_samples": samples, "unallocated": unallocated,
                "device_reported_grams": reported, "uncertain_events": gaps,
                "complete": False}

    def rolling_logged(self, day, tz, days):
        if days not in (7, 30):
            raise ValueError("Unsupported window")
        end = date.fromisoformat(day)
        values = [self.daily((end - timedelta(days=i)).isoformat(), tz)["logged_kcal_subtotal"]
                  for i in range(days)]
        known = [v for v in values if v is not None]
        return {"logged_day_average_kcal": sum(known) / len(known) if known else None,
                "days_with_logs": len(known), "window_days": days,
                "actual_intake_average_kcal": None}
