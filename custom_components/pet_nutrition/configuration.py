"""Pure configuration safety helpers; no Home Assistant dependencies."""

SOURCE_KEYS = ("bowl_entity", "consumed_total_entity", "dispensed_total_entity")
MODE_KEY = "operating_mode"


def migrate_options(options):
    """Preserve existing options but force observation at the v1 boundary."""
    return {**options, MODE_KEY: "observation"}


def source_errors(current, proposed):
    """Protect identity and existing statistical series from source replacement."""
    errors = {}
    if not proposed.get(SOURCE_KEYS[0]):
        errors[SOURCE_KEYS[0]] = "invalid_mass"
    values = [proposed[k] for k in SOURCE_KEYS if proposed.get(k)]
    if len(values) != len(set(values)):
        errors["base"] = "duplicate_sources"
    for key in SOURCE_KEYS:
        if current.get(key) and current[key] != proposed.get(key):
            errors[key] = "source_locked"
    return errors


def apply_sources(data, proposed):
    """Add new sources without changing unrelated or historical settings."""
    if source_errors(data, proposed):
        raise ValueError("Invalid source change")
    result = dict(data)
    for key in SOURCE_KEYS:
        if proposed.get(key):
            result[key] = proposed[key]
    return result
