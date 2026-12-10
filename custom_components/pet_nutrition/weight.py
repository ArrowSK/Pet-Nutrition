"""Persistent owner-observed weight history; descriptive trends, never diet prescriptions."""
from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo
from .ledger import valid_mass, utc_stamp


def weight_valid(kg):
    return valid_mass(kg) and 0.1 <= kg <= 200


class WeightHistory:
    def __init__(self, snapshot=None):
        data = snapshot if snapshot is not None else {
            "schema": 1, "observations": {}, "target_kg": None,
            "loss_limit_pct_week": None}
        if data.get("schema") != 1:
            raise ValueError("Unsupported weight schema")
        self.observations = {}
        self.target_kg = None
        self.loss_limit_pct_week = None
        for observation in data["observations"].values():
            self.record(**observation)
        self.set_target(data["target_kg"])
        self.set_loss_limit(data["loss_limit_pct_week"])

    def record(self, *, observation_id, kg, timestamp):
        if not isinstance(observation_id, str) or not observation_id.strip() or not weight_valid(kg):
            raise ValueError("Invalid weight observation")
        record = {"observation_id": observation_id, "kg": kg,
                  "timestamp": utc_stamp(timestamp)}
        if observation_id in self.observations:
            if self.observations[observation_id] != record:
                raise ValueError("Conflicting observation ID")
            return False
        self.observations[observation_id] = record
        return True

    def set_target(self, kg):
        if kg is not None and not weight_valid(kg):
            raise ValueError("Invalid target weight")
        self.target_kg = kg

    def set_loss_limit(self, pct_week):
        if pct_week is not None and (
                not valid_mass(pct_week) or not 0 < pct_week <= 100):
            raise ValueError("Enter an owner-approved positive weekly percentage")
        self.loss_limit_pct_week = pct_week

    def snapshot(self):
        return {"schema": 1, "observations": {k: dict(v) for k, v in self.observations.items()},
                "target_kg": self.target_kg, "loss_limit_pct_week": self.loss_limit_pct_week}

    def latest(self):
        return max(self.observations.values(),
                   key=lambda r: (datetime.fromisoformat(r["timestamp"]), r["observation_id"]),
                   default=None)

    def summary(self, as_of, tz):
        """Daily medians avoid overweighting days with repeated weigh-ins."""
        now = datetime.fromisoformat(utc_stamp(as_of))
        zone = ZoneInfo(tz)
        today = now.astimezone(zone).date()
        grouped = {}
        eligible = []
        for record in self.observations.values():
            stamp = datetime.fromisoformat(record["timestamp"])
            if stamp > now:
                continue
            eligible.append(record)
            grouped.setdefault(stamp.astimezone(zone).date(), []).append(record["kg"])
        points = sorted((day, median(values)) for day, values in grouped.items())
        latest = max(eligible, key=lambda r: (datetime.fromisoformat(r["timestamp"]),
                                              r["observation_id"]), default=None)
        current = latest["kg"] if latest else None
        baseline = points[0][1] if points else None
        target = self.target_kg
        progress = None
        if current is not None and target is not None and baseline > target:
            # Do not clip: negative progress and overshoot remain visible.
            progress = 100 * (baseline - current) / (baseline - target)

        def trend(window):
            data = [(d, kg) for d, kg in points if (today - d).days < window]
            span = (data[-1][0] - data[0][0]).days if data else 0
            result = {"days": len(data), "span_days": span, "kg_week": None,
                      "loss_pct_week": None}
            if len(data) < 3 or span < (4 if window == 7 else 14):
                return result
            x = [(d - data[0][0]).days for d, _ in data]
            y = [kg for _, kg in data]
            mx, my = sum(x) / len(x), sum(y) / len(y)
            slope = sum((a-mx)*(b-my) for a,b in zip(x,y)) / sum((a-mx)**2 for a in x)
            result["kg_week"] = 7 * slope
            result["loss_pct_week"] = -100 * 7 * slope / y[0]
            return result

        short, long = trend(7), trend(30)
        limit = self.loss_limit_pct_week
        age = (now - datetime.fromisoformat(latest["timestamp"])).total_seconds() / 86400 if latest else None
        rapid = None
        if limit is not None and age is not None and age <= 7:
            rates = [r["loss_pct_week"] for r in (short, long) if r["loss_pct_week"] is not None]
            if rates:
                rapid = any(rate > limit for rate in rates)
        eta = None
        # A linear extrapolation is not a physiological prediction. Suppress stale,
        # short, stationary, increasing or already-at-target series.
        if (current is not None and target is not None and current > target
                and age <= 7 and long["kg_week"] is not None
                and long["kg_week"] < 0 and short["kg_week"] is not None
                and short["kg_week"] < 0 and rapid is not True):
            days = (current-target) / (-long["kg_week"]) * 7
            if days <= 365:
                eta = (today + timedelta(days=round(days))).isoformat()
        return {"current_kg": current, "target_kg": target, "baseline_kg": baseline,
                "remaining_kg": current-target if current is not None and target is not None else None,
                "progress_pct": progress, "weight_change_pct": 100*(current-baseline)/baseline
                if current is not None else None, "last_observation": latest["timestamp"] if latest else None,
                "days_since_observation": age, "observation_count": len(eligible),
                "trend_7d": short, "trend_30d": long, "loss_limit_pct_week": limit,
                "rapid_loss_flag": rapid, "linear_target_date": eta}
