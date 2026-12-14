"""Independent HA reachability policy; runs outside HA via an injected probe."""
from datetime import datetime
from .ledger import utc_stamp

class OutageWatchdog:
    def __init__(self, *, failures_required, successes_required, snapshot=None):
        for value in (failures_required, successes_required):
            if type(value) is not int or value < 1:
                raise ValueError("Explicit consecutive probe thresholds required")
        self.failures_required = failures_required
        self.successes_required = successes_required
        data = snapshot if snapshot is not None else {
            "schema": 1, "failures": 0, "successes": 0, "outage": False, "last": None}
        if data.get("schema") != 1 or type(data.get("outage")) is not bool:
            raise ValueError("Invalid watchdog snapshot")
        for key in ("failures", "successes"):
            if type(data.get(key)) is not int or data[key] < 0:
                raise ValueError("Invalid watchdog counter")
        self.data = dict(data)
        if self.data["last"] is not None:
            self.data["last"] = utc_stamp(self.data["last"])

    def observe(self, reachable, now):
        stamp = utc_stamp(now)
        if self.data["last"] and datetime.fromisoformat(stamp) <= datetime.fromisoformat(self.data["last"]):
            return {"active": {"ha_unreachable"} if self.data["outage"] else set(), "resolved": set()}
        self.data["last"] = stamp
        if reachable is True:
            self.data["failures"] = 0
            self.data["successes"] += 1
            if self.data["successes"] >= self.successes_required:
                self.data["outage"] = False
                return {"active": set(), "resolved": {"ha_unreachable", "watchdog_unknown"}}
        elif reachable is False:
            self.data["successes"] = 0
            self.data["failures"] += 1
            if self.data["failures"] >= self.failures_required:
                self.data["outage"] = True
        else:
            self.data["successes"] = self.data["failures"] = 0
            return {"active": {"watchdog_unknown"} | ({"ha_unreachable"} if self.data["outage"] else set()), "resolved": set()}
        return {"active": {"ha_unreachable"} if self.data["outage"] else set(), "resolved": {"watchdog_unknown"}}

    def snapshot(self):
        return dict(self.data)
