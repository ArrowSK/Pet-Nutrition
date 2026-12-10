# Checkpoint 6 — native dashboard UX

Repository-only implementation. The previous observation.yaml remains unchanged. The new builder creates a separate native Sections dashboard with five top-level views and one logging subview. No dashboard installation or existing UI modification occurs.

## Design brief

Use Apple HIG-inspired clarity, hierarchy and restrained presentation and Material-inspired grouped surfaces, consistent iconography and responsive layout, within native Home Assistant capabilities. Two-column sections on wider screens; responsive native layout on mobile. Text labels accompany meaningful icons and status values; no red/green-only encoding, decorative charts, invented totals or hardcoded theme colors. Use native theme and controls for accessibility. Focus overview on logged calories, bowl mass, current mode and weight; move details into dedicated views. No custom frontend dependencies.

Progressive disclosure is implemented with separate views, a logging subview, and native more-info dialogs. Native cards are not arbitrarily collapsible; no unsupported custom accordion card is introduced. Actual consumption remains explicitly unknown; partial logged calories are never labeled as complete intake. Graphs show Recorder history only, not guaranteed long-term records.

## Generate offline

Use a synthetic registry fixture for development. After a separately authorized deployment, the owner may supply a local entity registry export containing only relevant rows, with entity_id, unique_id, platform, config_entry_id and disabled_by fields.

```sh
python scripts/render_dashboard.py --registry entities.json --entry-id YOUR_ENTRY_ID --output pet-nutrition.yaml
```

The script performs no network access, reads no HA instance, and refuses to overwrite an existing output. It resolves IDs by config-entry and unique-ID identity, not pet name or assumed entity IDs. Missing/disabled required entities, duplicate identities and invalid domains fail clearly. Optional counters appear only if available. Output is JSON, a YAML-compatible serialization for the owner's manual review/import. No automatic registration, installation or deployment.

## Known limitations

Native action forms provide food logging; the dashboard has a dedicated instruction subview, but no embedded meal composer or one-tap recording yet. Native relative navigation, card schema, responsive layout, accessibility, icon rendering and actual HA frontend behaviour require isolated browser/HA validation. No visual verification has been performed. The test suite checks paths, entity references and absence of actuator actions, not rendered UX. A custom form would need a separate design and frontend implementation. Do not claim formal HIG or Material compliance.

No live HA, CATLINK or production access.
