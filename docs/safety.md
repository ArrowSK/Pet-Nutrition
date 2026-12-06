# Safety and release gates

v0.1 is observation only. No feeder writes, scheduled dispensing, diet changes or automated recommendations are allowed. A source counter labeled total_increasing is not proof of correct semantics: validate against weighed food and external manual dispensing. Bowl mass alone is not consumption.

Before any control release:
1. Validate nominal and actual portion mass, units, timestamps, stale readings, bowl removal, manual additions and removal, spillage, eating and concurrent dispensing. Confirm history completeness and duplicate detection.
2. Persist an idempotent transaction ledger, cumulative confirmed quantities and pending commands across restart; reconcile before dispatch. Unknown consumption remains unknown. Preserve uncertainty and coverage.
3. Explicit opt-in; observe at least 14 days. Owner-approved calorie and gram budget only. No algorithm may reduce food independently.
4. Verify fallback feeding with HA, network and cloud unavailable. Never run independent full native and HA schedules together. Alert on empty bowl, failure and appetite changes; maintain human fallback.
5. Test midnight, time zones, daylight saving, missing data, restart during a command, duplicate acknowledgments, bowl washing, manual feed, low hopper and mechanical failure.
6. 10 g portions cannot implement arbitrary gram targets daily. Any multi-day budget must have safe daily bounds and no compensatory withholding. A human must approve changes.
7. Provide year-long confirmed daily totals, coverage, weight observations and CSV export, plus wet food and treat logging. No backfill based on invented data.
8. Test HA lifecycle, HACS validation and actual hardware in observation before enabling control. Record test evidence. Target weight and nutrition plan are veterinary decisions.
