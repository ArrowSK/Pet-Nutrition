"""Diagnostic warnings only: no medical inference, feeding or service dispatch."""
from datetime import datetime
from .ledger import valid_mass, utc_stamp

DEFAULTS = {"notifications": False, "bowl_stale_minutes": 30,
            "weight_stale_days": 7, "cooldown_minutes": 60}


def settings(options):
    result = dict(DEFAULTS)
    result["notifications"] = options.get("notifications") is True
    for key in ("bowl_stale_minutes", "weight_stale_days", "cooldown_minutes"):
        value = options.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= (365 if key == "weight_stale_days" else 10080):
            result[key] = value
    return result


def assess(*, options, now, bowl, daily, weight, storage_healthy):
    """Separate measured threshold violations from monitoring limitations."""
    config = settings(options)
    current = datetime.fromisoformat(utc_stamp(now))
    alerts = {}
    def add(key, category, message):
        alerts[key] = {"category": category, "message": message}
    if not storage_healthy:
        add("storage", "system", "Recording failed or is unavailable. Review integration storage.")
    if not bowl or not valid_mass(bowl.get("grams")):
        add("bowl_missing", "data_quality", "Bowl mass unavailable. Check the sensor; intake is unknown.")
    else:
        age = (current - datetime.fromisoformat(utc_stamp(bowl["timestamp"]))).total_seconds()
        if age < 0 or age > 60 * config["bowl_stale_minutes"]:
            add("bowl_stale", "data_quality", "Bowl measurement is stale or timestamp invalid. Check the feeder.")
    age = weight.get("days_since_observation")
    if not valid_mass(age) or age > config["weight_stale_days"]:
        add("weight_stale", "data_quality", "A recent measured body weight is missing.")
    if weight.get("rapid_loss_flag") is True:
        add("weight_threshold", "threshold", "Recorded weight trend exceeds your configured loss threshold. Review measurements and consult the veterinarian.")
    if daily.get("uncertain_events", 0):
        add("unreconciled", "data_quality", "Feeder evidence contains gaps or unresolved changes. Do not treat these as consumption.")
    # Incomplete intake is an ongoing limitation, not an alarm about appetite.
    return {"alerts": alerts, "intake_complete": daily.get("complete") is True,
            "appetite_status": "unknown", "feeding_control": False}


class AlertJournal:
    """Persist successful notification timestamps and active keys for deduplication."""
    def __init__(self, snapshot=None):
        data = snapshot if snapshot is not None else {"schema": 1, "sent": {}}
        if data.get("schema") != 1:
            raise ValueError("Unsupported alert schema")
        self.sent = {key: utc_stamp(value) for key, value in data["sent"].items()}

    def due(self, alerts, now, cooldown_minutes):
        current = datetime.fromisoformat(utc_stamp(now))
        return [key for key in alerts if key not in self.sent or
                (current-datetime.fromisoformat(self.sent[key])).total_seconds() >= cooldown_minutes*60]

    def mark(self, key, now):
        self.sent[key] = utc_stamp(now)

    def snapshot(self):
        return {"schema": 1, "sent": dict(self.sent)}
