"""Observation-only ledger. Device reports are not proof of ingestion."""
from datetime import datetime, timezone
from math import isfinite

KINDS = frozenset({"dispensed_reported", "consumed_reported", "consumed_verified",
                   "consumed_estimated", "manual_add", "manual_remove",
                   "unallocated_dispensed", "unallocated_consumed", "wet", "treat", "unreconciled", "gap", "baseline", "reset"})
MASS_REQUIRED = KINDS - {"gap", "baseline", "reset", "unreconciled"}


def valid_mass(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and value >= 0)


def utc_stamp(value):
    if not isinstance(value, str):
        raise ValueError("Timestamp must be an ISO string")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("Timestamp must include timezone")
    return stamp.astimezone(timezone.utc).isoformat()


class Ledger:
    """Append-only evidence with durable per-source baselines and deduplication."""

    def __init__(self, snapshot=None):
        self.events = []
        self.keys = {}
        self.baselines = {}
        self.watermarks = {}
        if snapshot is not None:
            if snapshot.get("schema") != 1:
                raise ValueError("Unsupported ledger schema")
            for event in snapshot["events"]:
                self.append(**event)
            self.watermarks = {k: utc_stamp(v) for k, v in snapshot.get("watermarks", {}).items()}
            for role, baseline in snapshot["baselines"].items():
                if role not in ("bowl", "consumed", "dispensed"):
                    raise ValueError("Invalid baseline role")
                if not valid_mass(baseline["grams"]):
                    raise ValueError("Invalid baseline mass")
                self.baselines[role] = {
                    "source": baseline["source"],
                    "grams": baseline["grams"],
                    "timestamp": utc_stamp(baseline["timestamp"]),
                }

    def append(self, *, key, kind, timestamp, source, grams=None, note=""):
        if (not isinstance(key, str) or not key or not isinstance(source, str)
                or not source or kind not in KINDS or not isinstance(note, str)):
            raise ValueError("Invalid evidence")
        if (grams is not None and not valid_mass(grams)
                or kind in MASS_REQUIRED and grams is None):
            raise ValueError("Invalid mass")
        record = {"key": key, "kind": kind, "timestamp": utc_stamp(timestamp),
                  "source": source, "grams": grams, "note": note}
        if key in self.keys:
            if self.keys[key] != record:
                raise ValueError("Conflicting duplicate event")
            return False
        self.events.append(record)
        self.keys[key] = record
        return True

    def snapshot(self):
        return {"schema": 1, "watermarks": dict(self.watermarks), "events": [dict(e) for e in self.events],
                "baselines": {k: dict(v) for k, v in self.baselines.items()}}
