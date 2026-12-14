"""Conservative source reconciliation; never infer confirmed ingestion from bowl mass."""
from zoneinfo import ZoneInfo
from .ledger import valid_mass, utc_stamp


class Reconciler:
    """Process timestamped observations into a single evidence ledger."""

    def __init__(self, ledger, *, consumed_source=None, noise_g=2.0,
                 max_gap_seconds=900, timezone="UTC"):
        self.zone = ZoneInfo(timezone)
        if not valid_mass(noise_g) or not valid_mass(max_gap_seconds) or max_gap_seconds == 0:
            raise ValueError("Invalid observation parameters")
        self.ledger = ledger
        self.consumed_source = consumed_source
        self.noise_g = noise_g
        self.max_gap_seconds = max_gap_seconds

    def observe(self, role, source, value, timestamp):
        if role not in ("bowl", "consumed", "dispensed"):
            raise ValueError("Unknown observation role")
        timestamp = utc_stamp(timestamp)
        key = f"{role}:{source}:{timestamp}"
        previous = self.ledger.baselines.get(role)
        # Compare actual instants, not lexicographic timestamp strings.
        from datetime import datetime
        if key in self.ledger.keys:
            return False
        watermark = self.ledger.watermarks.get(role)
        if watermark and datetime.fromisoformat(timestamp) <= datetime.fromisoformat(watermark):
            return False
        self.ledger.watermarks[role] = timestamp
        if previous and datetime.fromisoformat(timestamp) <= datetime.fromisoformat(previous["timestamp"]):
            return False

        def emit(kind, grams=None, note=""):
            return self.ledger.append(key=key, kind=kind, source=source,
                                      timestamp=timestamp, grams=grams, note=note)

        if not valid_mass(value):
            emit("gap", note="Unavailable or invalid source; next sample re-baselines")
            self.ledger.baselines.pop(role, None)
            return True

        if previous is None or previous["source"] != source:
            emit("baseline", value, "No quantity inferred from first sample or source change")
        else:
            elapsed = (datetime.fromisoformat(timestamp)
                       - datetime.fromisoformat(previous["timestamp"])).total_seconds()
            delta = value - previous["grams"]
            cross_day = (datetime.fromisoformat(timestamp).astimezone(self.zone).date()
                         != datetime.fromisoformat(previous["timestamp"]).astimezone(self.zone).date())
            if cross_day and role != "bowl" and delta > 0:
                emit("unallocated_" + role, delta, "Interval crosses local midnight from " + previous["timestamp"])
            elif cross_day or (role == "bowl" and elapsed > self.max_gap_seconds):
                emit("gap", note="Local date changed or bowl sample too old")
            elif role != "bowl":
                if delta < 0:
                    emit("reset", note="Counter decreased; quantity across reset unknown")
                elif delta > 0:
                    emit("consumed_reported" if role == "consumed" else "dispensed_reported",
                         delta, "Configured cumulative counter; not independent verification")
                else:
                    emit("baseline", value, "Counter unchanged")
            elif abs(delta) > self.noise_g:
                # A decrease can be eating, spillage, cleaning or manual removal.
                # A configured consumption counter takes precedence; do not sum bowl deltas.
                emit("unreconciled", abs(delta),
                     "Bowl increase" if delta > 0 else
                     "Bowl decrease; consumption counter takes precedence" if self.consumed_source else
                     "Bowl decrease; ingestion not established")
            else:
                emit("baseline", value, "Bowl variation within observation tolerance")
        self.ledger.baselines[role] = {"source": source, "grams": value, "timestamp": timestamp}
        return True
