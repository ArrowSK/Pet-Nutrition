"""Persistent local sensor accounting, independent of feeder manufacturer."""
from datetime import datetime
from zoneinfo import ZoneInfo
from .ledger import utc_stamp, valid_mass
from .local_sources import bowl_movement

class LocalAccounting:
    """Track net bowl movements and reported counter increments separately.

    Restart, gaps, resets and ambiguous readings invalidate continuity.
    No combination of ordinary sensor deltas proves complete food accounting.
    """
    def __init__(self, *, source_id, timezone, max_gap_seconds, noise_g, snapshot=None):
        if not isinstance(source_id,str) or not source_id:
            raise ValueError("Source identity required")
        self.zone=ZoneInfo(timezone)
        if type(max_gap_seconds) is not int or max_gap_seconds<=0 or not valid_mass(noise_g):
            raise ValueError("Invalid sampling parameters")
        self.source_id=source_id
        self.max_gap=max_gap_seconds
        self.noise=noise_g
        data=snapshot or {"schema":1,"source_id":source_id,"timezone":timezone,"days":{},"last":{}}
        if data.get("schema")!=1 or data.get("source_id")!=source_id or data.get("timezone")!=timezone:
            raise ValueError("Accounting source identity changed")
        import copy
        self.days=copy.deepcopy(data["days"])
        self.last=copy.deepcopy(data["last"])
        self.watermarks={k:utc_stamp(v) for k,v in data.get("watermarks",{}).items()}
        for role,row in self.last.items():
            stamp=utc_stamp(row["timestamp"])
            if role not in self.watermarks or datetime.fromisoformat(stamp)>datetime.fromisoformat(self.watermarks[role]):
                self.watermarks[role]=stamp
        for row in self.days.values():
            if any(not valid_mass(row[k]) for k in ("bowl_increase_g","bowl_decrease_g","dispensed_reported_g","consumed_reported_g")):
                raise ValueError("Invalid accounting totals")
        for role,row in self.last.items():
            if role not in {"bowl","dispensed","consumed"} or not valid_mass(row["grams"]):
                raise ValueError("Invalid last sample")
            utc_stamp(row["timestamp"])
        # Never infer movement across a process restart.
        self.last={}
        self.timezone=timezone

    def observe(self,role,value,timestamp):
        if role not in {"bowl","dispensed","consumed"}:
            raise ValueError("Unknown source role")
        stamp=utc_stamp(timestamp)
        current=datetime.fromisoformat(stamp)
        day=current.astimezone(self.zone).date().isoformat()
        prev=self.last.get(role)
        if role in self.watermarks and current<=datetime.fromisoformat(self.watermarks[role]):
            return False
        self.watermarks[role]=stamp
        row=self.days.setdefault(day,{"bowl_increase_g":0,"bowl_decrease_g":0,
            "dispensed_reported_g":0,"consumed_reported_g":0,"gaps":0,"samples":0})
        if not valid_mass(value):
            row["gaps"]+=1
            self.last.pop(role,None)
            return True
        row["samples"]+=1
        if prev is None:
            row["gaps"]+=1
        else:
            before=datetime.fromisoformat(prev["timestamp"])
            if before.astimezone(self.zone).date().isoformat()!=day:
                if role != "bowl" and value > prev["grams"]:
                    key = "unallocated_" + role + "_g"
                    row[key] = row.get(key, 0) + value - prev["grams"]
                row["gaps"] += 1
            elif role == "bowl" and (current-before).total_seconds()>self.max_gap:
                row["gaps"]+=1
            elif role=="bowl":
                movement=bowl_movement(prev["grams"],value,noise_g=self.noise)
                row["bowl_increase_g"]+=movement["increase_g"]
                row["bowl_decrease_g"]+=movement["decrease_g"]
            elif value<prev["grams"]:
                row["gaps"]+=1
            else:
                row[role+"_reported_g"]+=value-prev["grams"]
        self.last[role]={"grams":value,"timestamp":stamp}
        return True

    def summary(self,day):
        row=self.days.get(day)
        return {**(row or {}),"accounting_complete":False,
            "actual_consumed_g":None,"total_additions_upper_g":None,
            "quality":"partial_observed" if row else "unknown"}

    def snapshot(self):
        import copy
        return {"schema":1,"source_id":self.source_id,"timezone":self.timezone,
            "days":copy.deepcopy(self.days),"last":copy.deepcopy(self.last),
            "watermarks":dict(self.watermarks)}
