"""Mirror explicitly selected sources, without writing to feeder."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfMass
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from .const import CONF_BOWL, CONF_CONSUMED, CONF_DISPENSED
from .mass import grams
from .readiness import budget_review
from .advisory import advisory_status, operating_mode
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

async def async_setup_entry(hass, entry, async_add_entities):
    """Expose available mass measurements."""
    async_add_entities([ReportedSummary(entry,*fields) for fields in (
        ("profile_kg","Reference weight","kg"),("difference_kg","Reference difference to target","kg"),
        ("reported_g","Feeder reported eaten today","g"),("events","Reported meals today",None),
        ("reported_dry_kcal","Estimated dry energy today","kcal"),
        ("combined_estimate_kcal","Estimated meal subtotal today","kcal"),
        ("status","Meal event data",None))])
    definitions = ((CONF_BOWL, "Bowl mass", SensorStateClass.MEASUREMENT),
                   (CONF_CONSUMED, "Consumed total", SensorStateClass.TOTAL_INCREASING),
                   (CONF_DISPENSED, "Dispensed total", SensorStateClass.TOTAL_INCREASING))
    async_add_entities([MassMirror(entry, key, name, state_class)
                        for key, name, state_class in definitions if entry.data.get(key)])

    async_add_entities([
        NutritionSummary(entry, key, label, unit)
        for key, label, unit in (
            ("logged_kcal_subtotal", "Logged calories today", "kcal"),
            ("budget_kcal", "Approved daily calorie budget", "kcal"),
            ("budget_less_logged_kcal", "Budget less logged calories (partial)", "kcal"),
            ("actual_total_kcal", "Actual daily calories", "kcal"),
            ("actual_remaining_kcal", "Actual remaining calories", "kcal"),
            ("dry_equivalent_g", "Partial log balance in dry food equivalent", "g"),
            ("dry", "Logged dry food today", "g"),
            ("wet", "Logged wet food today", "g"),
            ("treat", "Logged treats today", "g"),
            ("average7", "Logged calorie average 7 days", "kcal"),
            ("average30", "Logged calorie average 30 days", "kcal"),
        )
    ])


    async_add_entities([
        WeightSummary(entry, key, label, unit)
        for key, label, unit in (
            ("current_kg", "Latest measured weight", "kg"),
            ("remaining_kg", "Weight difference to target", "kg"),
            ("progress_pct", "Weight progress since first recorded weigh-in", "%"),
            ("weight_change_pct", "Weight change since first recorded weigh-in", "%"),
            ("trend_7d.kg_week", "Weight trend 7 days", "kg/week"),
            ("trend_30d.kg_week", "Weight trend 30 days", "kg/week"),
            ("trend_7d.loss_pct_week", "Weight loss rate 7 days", "%/week"),
            ("trend_30d.loss_pct_week", "Weight loss rate 30 days", "%/week"),
            ("days_since_observation", "Days since weigh-in", "d"),
            ("linear_target_date", "Linear target date estimate", None),
            ("rapid_loss_flag", "Weight loss threshold status", None),
        )
    ])


    async_add_entities([AlertSummary(entry), LocalAccountingSummary(entry)])
    if entry.options.get("control_draft"):
        async_add_entities([ControlStatus(entry)])

    async_add_entities([
        AdvisorySummary(entry, "mode", "Operating mode"),
        AdvisorySummary(entry, "status", "Advisory status"),
    ])


class ControlStatus(SensorEntity):
    """Read-only configured control status; displays current supervision and evidence."""
    _attr_should_poll = True

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_control_status"
        self._attr_name = f"{entry.title} Controlled feeding status"

    async def async_update(self):
        runtime = self.entry.runtime_data
        if runtime.control and runtime.control.refresh:
            await runtime.control.refresh(datetime.now(timezone.utc))
        result = dict(runtime.control_status)
        self._attr_native_value = "armed" if result.get("armed") else result["reason"]
        self._attr_extra_state_attributes = result


class LocalAccountingSummary(SensorEntity):
    """Read-only partial local food movement accounting."""
    _attr_should_poll = True

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_local_accounting"
        self._attr_name = f"{entry.title} Local food accounting"

    async def async_update(self):
        result = self.entry.runtime_data.local_accounting_summary(datetime.now(timezone.utc))
        self._attr_native_value = result["quality"]
        self._attr_extra_state_attributes = result


class AlertSummary(SensorEntity):
    """Diagnostic status in both modes; notifications are separately opt-in."""
    _attr_should_poll = True

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_monitoring_alerts"
        self._attr_name = f"{entry.title} Monitoring alerts"

    async def async_update(self):
        result = self.entry.runtime_data.alert_status(datetime.now(timezone.utc))
        self._attr_native_value = len(result["alerts"])
        self._attr_extra_state_attributes = result


class AdvisorySummary(SensorEntity):
    """Read-only mode and review guidance; no actuator calls."""
    _attr_should_poll = True

    def __init__(self, entry, key, label):
        self.entry = entry
        self.key = key
        self._attr_unique_id = f"{entry.entry_id}_advisory_{key}"
        self._attr_name = f"{entry.title} {label}"

    async def async_update(self):
        runtime = self.entry.runtime_data
        options = self.entry.options
        if operating_mode(options) == "observation":
            result = advisory_status(options, {}, {})
        else:
            tz = self.hass.config.time_zone
            now = datetime.now(timezone.utc)
            today = now.astimezone(ZoneInfo(tz)).date().isoformat()
            result = advisory_status(
                options, runtime.daily(today),
                runtime.weight.summary(now.isoformat(), tz),
                storage_healthy=runtime.active and not runtime.failed,
            )
        self._attr_native_value = result[self.key]
        self._attr_extra_state_attributes = {
            "reasons": result["reasons"], "review_steps": result["review_steps"],
            "requires_owner_review": True, "controlled_feeding_available": getattr(runtime, "control_status", {}).get("can_arm", False),
        }


class WeightSummary(SensorEntity):
    """Descriptive weight indicators, not a veterinary feeding prescription."""
    _attr_should_poll = True

    def __init__(self, entry, key, label, unit):
        self.entry = entry
        self.key = key
        self._attr_unique_id = f"{entry.entry_id}_weight_{key.replace('.', '_')}"
        self._attr_name = f"{entry.title} {label}"
        self._attr_native_unit_of_measurement = unit

    async def async_update(self):
        result = self.entry.runtime_data.weight.summary(
            datetime.now(timezone.utc).isoformat(), self.hass.config.time_zone)
        value = result
        for part in self.key.split("."):
            value = value[part]
        if self.key == "rapid_loss_flag" and value is not None:
            value = "above_threshold" if value else "within_threshold"
        self._attr_native_value = value
        self._attr_extra_state_attributes = {
            "observation_count": result["observation_count"],
            "last_observation": result["last_observation"],
            "loss_limit_pct_week": result["loss_limit_pct_week"],
            "trend_7d_days": result["trend_7d"]["days"],
            "trend_30d_days": result["trend_30d"]["days"],
        }


class RefreshOnMeal(SensorEntity):
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        from homeassistant.helpers.dispatcher import async_dispatcher_connect
        @callback
        def refresh():
            self.async_schedule_update_ha_state(True)
        self.async_on_remove(async_dispatcher_connect(self.hass,"pet_nutrition_meals_"+self.entry.entry_id,refresh))


class NutritionSummary(RefreshOnMeal):
    """Partial logged intake, explicitly not a complete consumption total."""
    _attr_should_poll = True

    def __init__(self, entry, key, label, unit):
        self.entry = entry
        self.key = key
        self._attr_unique_id = f"{entry.entry_id}_nutrition_{key}"
        self._attr_name = f"{entry.title} {label}"
        self._attr_native_unit_of_measurement = unit

    async def async_update(self):
        runtime = self.entry.runtime_data
        tz = self.hass.config.time_zone
        today = datetime.now(ZoneInfo(tz)).date().isoformat()
        if self.key == "dry_equivalent_g":
            current = datetime.now(timezone.utc)
            review = budget_review(runtime.daily(today), runtime.energy_density,
                runtime.weight.summary(current.isoformat(), tz),
                runtime.control.scheduler.plan if runtime.control else None)
            self._attr_native_value = review["dry_equivalent_g"]
            self._attr_extra_state_attributes = {"partial": True, "review": review["reason"],
                "serving_recommendation": False}
        elif self.key in ("average7", "average30"):
            result = runtime.nutrition.rolling_logged(today, tz, int(self.key[7:]))
            self._attr_native_value = result["logged_day_average_kcal"]
            self._attr_extra_state_attributes = result
        else:
            result = runtime.daily(today)
            self._attr_native_value = (result["logged_grams"][self.key]
                                       if self.key in ("dry", "wet", "treat") else result[self.key])
            self._attr_extra_state_attributes = {
                "complete": result["complete"],
                "device_reported_grams": result["device_reported_grams"],
                "unallocated_grams": result["unallocated"],
                "uncertain_events": result["uncertain_events"],
            }


class MassMirror(SensorEntity):
    """Read-only HA source mirror, normalized to grams."""
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS

    def __init__(self, entry, key, name, state_class):
        self._source = entry.data[key]
        self._attr_name = f"{entry.title} {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_state_class = state_class
        self._attr_available = False

    @callback
    def _read(self):
        state = self.hass.states.get(self._source)
        value = None
        if state is not None:
            if self._attr_state_class != SensorStateClass.TOTAL_INCREASING or state.attributes.get("state_class") == "total_increasing":
                value = grams(state.state, state.attributes.get("unit_of_measurement"))
        self._attr_native_value = value
        self._attr_available = value is not None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_state_change_event(self.hass, [self._source], self._changed))
        self._read()

    @callback
    def _changed(self, event):
        self._read()
        self.async_write_ha_state()


class ReportedSummary(RefreshOnMeal):
    """Separate device observations from manual intake and safety calculations."""
    _attr_should_poll=True
    def __init__(self,entry,key,label,unit):
        self.entry,self.key=entry,key
        self._attr_unique_id=f"{entry.entry_id}_reported_{key}"
        self._attr_name=f"{entry.title} {label}"
        self._attr_native_unit_of_measurement=unit

    async def async_update(self):
        runtime=self.entry.runtime_data
        data=runtime.reports.summary(runtime)
        if self.key in ("profile_kg","difference_kg"):
            measured=runtime.weight.latest()
            value=measured["kg"] if measured else data["profile_kg"] or self.entry.data.get("initial_weight")
            origin="measured" if measured else "device_profile" if data["profile_kg"] else "configured"
            target=runtime.weight.target_kg or self.entry.data.get("target_weight")
            self._attr_native_value=value if self.key=="profile_kg" else round(value-target,3) if target and value else None
            self._attr_extra_state_attributes={"source":origin,"weight_entity":data["weight_source"]}
        elif self.key=="status":
            self._attr_native_value=data["history_status"]
            self._attr_extra_state_attributes=data
        else:
            self._attr_native_value=data[self.key]
            self._attr_extra_state_attributes={"complete":False,"source":data["event_source"]}
