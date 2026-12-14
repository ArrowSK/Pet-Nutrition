"""Bound the hot ledger. Keep exact report inputs for every local day."""

from datetime import datetime
from zoneinfo import ZoneInfo
from .ledger import valid_mass, utc_stamp

COUNTERS = (
    "dispensed_reported",
    "consumed_reported",
    "unallocated_dispensed",
    "unallocated_consumed",
)
RAW_LIMIT = 256


class History:
    def __init__(self, timezone, saved=None):
        self.zone = ZoneInfo(timezone)
        self.days = {}
        if saved is not None:
            if saved["timezone"] != timezone or saved["schema"] != 1:
                raise ValueError(
                    "Restore the original reporting timezone or migrate history"
                )
            for day, row in saved["days"].items():
                if (
                    self.day(utc_stamp(row["timestamp"])) != day
                    or row["kind"] != "summary"
                    or type(row["samples"]) != int
                    or type(row["gaps"]) != int
                    or not 0 <= row["gaps"] <= row["samples"]
                    or any(k in row and not valid_mass(row[k]) for k in COUNTERS)
                ):
                    raise ValueError("Invalid daily evidence")
                self.days[day] = dict(row)

    def day(self, stamp):
        return datetime.fromisoformat(stamp).astimezone(self.zone).date().isoformat()

    def compact(self, ledger):
        if len(ledger.events) <= RAW_LIMIT:
            return
        split = len(ledger.events) - RAW_LIMIT // 2
        for e in ledger.events[:split]:
            row = self.days.setdefault(
                self.day(e["timestamp"]),
                {
                    "kind": "summary",
                    "timestamp": e["timestamp"],
                    "samples": 0,
                    "gaps": 0,
                },
            )
            row["samples"] += 1
            kind = e["kind"]
            if kind in COUNTERS:
                row[kind] = row.get(kind, 0) + e["grams"]
            if kind in ("gap", "reset", "unreconciled") or kind.startswith(
                "unallocated_"
            ):
                row["gaps"] += 1
            del ledger.keys[e["key"]]
        del ledger.events[:split]

    def evidence(self, ledger, day=None):
        if day is None:
            return [*self.days.values(), *ledger.events]
        return ([self.days[day]] if day in self.days else []) + [
            e for e in ledger.events if self.day(e["timestamp"]) == day
        ]

    def snapshot(self):
        return {
            "schema": 1,
            "timezone": self.zone.key,
            "days": {k: dict(v) for k, v in self.days.items()},
        }
