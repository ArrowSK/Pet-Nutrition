# Checkpoint 3 — partial nutrition accounting

Repository-only preview, not a deployment. The existing entity IDs, dashboard and CATLINK code remain unchanged.

Three local HA actions add immutable food profiles, log owner-observed consumed grams (dry, wet or treat), and enter or clear an explicitly approved budget for a specific local date. Use the config entry ID, stable meal IDs and ISO timestamps with offsets. Duplicate identical meal IDs are idempotent; conflicting IDs are rejected. Changed food requires a new profile ID, preserving historical energy density.

New sensors expose logged daily mass by food type, logged kcal subtotal, explicit daily budget, budget less logged kcal (partial), and 7/30-day averages of logged days only. No budget or food energy density is invented. Actual total and remaining calories stay unknown because the completeness of records cannot be established. Device-reported counter mass is shown separately and is never automatically added to manual dry food logs, preventing double counting.

Limitations: no automatic dry-food calorie conversion until reliable source attribution and overlap reconciliation exist. No correction UI, effective-date scheduler, recurring budget, complete-day confirmation, food-profile management UI or dashboard redesign yet. Nutrition snapshots are separate from the evidence ledger; storage performance and retention remain pre-release gates. Polling summary sensors currently rescan the ledger; optimisation is required before deployment. Tests cover pure accounting, not HA action registration, persistence lifecycle or target-version compatibility.

No feeder calls, automated feeding or production access.
