"""Pure, explicit mass normalization."""
from math import isfinite

_FACTORS = {"g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237, "mg": 0.001}

def grams(value, unit):
    """Return finite nonnegative mass in grams, or None for unknown data."""
    if unit not in _FACTORS or isinstance(value, bool):
        return None
    try:
        result = float(value) * _FACTORS[unit]
    except (ValueError, TypeError, OverflowError):
        return None
    return result if isfinite(result) and result >= 0 else None
