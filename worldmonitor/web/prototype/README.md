# AETHERWATCH OSINT workspace

An interactive world-intelligence interface served at `/preview/` by `worldmonitor serve`.

## Connected capabilities

- Rotatable orthographic globe and flat map using local coastline geometry. Mouse drag, keyboard arrows, zoom and reset controls.
- Source, region, category and time-window filters against `/api/search`; debounced text search and sorting of the returned page.
- Geographic clusters summarize the returned page (maximum 100 records). Markers are regional reference points, never exact incident coordinates. Global, ocean and polar classifications remain in the list when they cannot be placed meaningfully.
- `/api/series` provides activity counts for the selected facets and period. The UI explicitly discloses that free-text search is not applied to this separate series. Selecting a bar reveals its time and count.
- Evidence inspection retains source URLs, original event timestamps, IDs and type-specific limitations. Save references in browser storage or export one record as JSON.
- `/api/health` provides index totals; `/api/snapshot` provides last published collector history and anomalies. Snapshot age and stale state remain visible. A failed or empty query is not represented as a calm situation.

## Boundaries

This interface reads real records from the local engine, not demonstration fixtures. It does not start collection jobs, expand the source registry, or claim to cover every public database. Source totals describe the full local store; map counts describe only the returned record page. The historical snapshot's collector status is not proof a collector is running now. The saved-evidence list preserves record references locally and is not an archival copy of source content.

There is no connected generative assistant, voice interface or autonomous JARVIS-like reasoning. The visual language takes inspiration from spatial command-center interfaces, while evidence and collection limits remain explicit.

## Verification

Browser checks covered desktop (1440 px) and phone (390 px), API-backed region and seismic filtering, projection switching, save/reopen/remove, and empty text search. Phone layout has no horizontal page overflow. JavaScript syntax and existing API regression checks pass. Asset query versions prevent mixed cached layouts during development.

The previous story-led preview is retained locally in `data/design-backups/story-refinement/`.
