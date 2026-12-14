"""Generic HA entity capability mapping and local food-movement accounting."""
from dataclasses import dataclass
from datetime import datetime
import re
from .mass import grams
from .ledger import utc_stamp, valid_mass

@dataclass(frozen=True)
class LocalSources:
    bowl_entity: str
    dispensed_total_entity: str | None = None
    consumed_total_entity: str | None = None
    animal_weight_entity: str | None = None
    healthy_entity: str | None = None
    native_enabled_entity: str | None = None

    def __post_init__(self):
        values=[]
        for key,value in vars(self).items():
            if value is None and key!="bowl_entity":
                continue
            domain="binary_sensor" if key in {"healthy_entity","native_enabled_entity"} else "sensor"
            if not isinstance(value,str) or not re.fullmatch(domain+r"\.[a-z0-9_]+",value):
                raise ValueError("Invalid source: "+key)
            values.append(value)
        if len(set(values))!=len(values):
            raise ValueError("Source roles must be distinct")


def read_mass(sample, now, max_age, *, counter=False):
    """Read normalized HA state; last reported freshness is not coverage."""
    try:
        if counter and sample.get("state_class")!="total_increasing":
            return None
        age=(datetime.fromisoformat(utc_stamp(now))-
             datetime.fromisoformat(utc_stamp(sample["timestamp"]))).total_seconds()
        if not 0<=age<=max_age:
            return None
        return grams(sample["state"],sample["unit"])
    except (TypeError,KeyError,ValueError,AttributeError):
        return None


def bowl_movement(before,after,*,noise_g):
    """Estimated movement, not confirmed feeding or consumption."""
    if not all(valid_mass(v) for v in (before,after,noise_g)):
        return {"increase_g":None,"decrease_g":None,"quality":"unknown"}
    delta=after-before
    return {"increase_g":delta if delta>noise_g else 0,
            "decrease_g":-delta if delta < -noise_g else 0,
            "quality":"estimated_net_movement"}


def conservative_daily_accounting(*, total_dispensed_upper_g, portion_upper_g,
                                  all_sources_covered, same_day, continuity_verified,
                                  portion_lower_g=None):
    """Use total additions as an upper bound on extras (no native subtraction).

    Coverage must be established independently, including manual additions.
    Lower portion bound is needed to derive a conservative count upper bound.
    No bowl-loss estimates or device-specific histories certify coverage.
    """
    unknown={"complete":False,"external_extra_grams_upper":None,
             "external_extra_portions_upper":None}
    if not all(flag is True for flag in (all_sources_covered,same_day,continuity_verified)):
        return unknown
    if not all(valid_mass(v) for v in (total_dispensed_upper_g,portion_upper_g,portion_lower_g)):
        return unknown
    if not 0<portion_lower_g<=portion_upper_g:
        return unknown
    import math
    return {"complete":True,"external_extra_grams_upper":total_dispensed_upper_g,
            "external_extra_portions_upper":math.ceil(total_dispensed_upper_g/portion_lower_g)}
