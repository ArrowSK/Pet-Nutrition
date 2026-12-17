"""Normalise attributed meal events. No vendor API or feeder actions."""

from datetime import datetime, timezone
from hashlib import sha256
import re
from .mass import grams as to_grams
from .ledger import valid_mass, utc_stamp


def parse_event(row, pet, now):
    """Require a stable ID, an explicit pet, time and mass. Reject ambiguous logs."""
    if not isinstance(row, dict):
        return None
    try:
        ident = row["id"]
        if type(ident) not in (int, str) or not str(ident).strip() or str(ident) == "0":
            return None
        if row.get("type") == "EAT":
            # Section fields contain units. Never derive grams from a bare total.
            if row.get("modifyFlag") or row.get("correctFlag"):
                return None
            name = row.get("petName") or str(row.get("event", "")).removesuffix(" ate")
            mass = re.fullmatch(
                r"(\d+(?:\.\d+)?)\s*(g|oz)", str(row["secondSection"]).strip()
            )
            duration = re.fullmatch(
                r"(\d+)\s*s", str(row.get("firstSection", "")).strip()
            )
            grams = to_grams(mass[1], mass[2])
            seconds = int(duration[1]) if duration else None
            stamp = datetime.fromtimestamp(int(row["createTime"]) / 1000, timezone.utc)
        elif row.get("type") == "meal":
            name = row["pet"]
            grams = row["grams"] if "grams" in row else to_grams(row["mass"], row["unit"])
            seconds = row.get("duration_s")
            stamp = datetime.fromisoformat(utc_stamp(row["timestamp"]))
        else:
            return None
        if (
            not isinstance(name, str)
            or not name.strip()
            or name.strip().casefold() != pet.strip().casefold()
        ):
            return None
        if (
            not valid_mass(grams)
            or not grams
            or stamp > now
            or (seconds is not None and not valid_mass(seconds))
        ):
            return None
        key = sha256(f"{row['type']}:{ident}".encode()).hexdigest()
        return key, {"timestamp": stamp.isoformat(), "grams": grams, "seconds": seconds}
    except (TypeError, KeyError, ValueError, AttributeError, OverflowError, OSError):
        return None


def summarise(events, density, daily):
    """Only combine distinct categories. A manual dry log may duplicate the feeder."""
    counter = daily.get("device_reported_grams", {}).get("consumed_reported")
    grams = sum(e["grams"] for e in events) if events else (
        counter if valid_mass(counter) and counter > 0 else None
    )
    dry = (
        round(grams * density / 100, 2)
        if grams is not None and valid_mass(density) and density > 0
        else None
    )
    manual = daily["logged_kcal"]
    overlap = manual["dry"] is not None and grams is not None
    estimate = (
        None
        if dry is None or overlap
        else round(dry + (manual["wet"] or 0) + (manual["treat"] or 0), 2)
    )
    last = max(events, key=lambda e: e["timestamp"], default={})
    return {
        "reported_g": grams,
        "intake_source": "events" if events else "counter" if grams else None,
        "events": len(events) if events else None,
        "reported_dry_kcal": dry,
        "combined_estimate_kcal": estimate,
        "manual_dry_overlap": overlap,
        "last_event": last.get("timestamp"),
        "last_grams": last.get("grams"),
        "last_duration_s": last.get("seconds"),
        "complete": False,
    }
