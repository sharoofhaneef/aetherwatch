# AETHERWATCH application interface

Status: proposed direction for discussion; no engine or UI implementation authorised by this document alone.

## Product intent

An independent world-monitor application with its own UI, engine, data and background jobs. Sentinel can discover, observe and operate the application through a structured interface. Manual operation must remain fully useful without Sentinel. Both interfaces invoke the same application services.

Design direction: an observatory for investigating change. Futuristic through spatial context, precise typography, responsive selection and visible time; readable enough for sustained research.

## Primary workflow

Open overview -> identify a change -> select a region or finding -> inspect supporting records and coverage -> compare periods -> save an investigation -> export or share its reference with Sentinel.

The interface must answer: What changed? Where? What supports it? How fresh is it? What can I do next?

## Application shell

- Left navigation: Overview, Investigations, Watchlists, Sources. Settings at the bottom.
- Top: application identity, global search/command launcher, collection freshness, optional Sentinel connection status.
- Centre: active workspace. The overview uses a map with selectable regions and clustered records alongside a ranked change list. Research uses a readable findings and evidence layout.
- Right inspector: selection details, source links, event and ingestion timestamps, uncertainty, coverage and available actions. Collapsible for focus.
- Bottom time control: selected period, comparison period and a clearly separated knowledge-replay mode. Show collection gaps on the timeline.

On smaller screens, stack list and map and turn the inspector into a drawer. All core actions must work by keyboard; use visible focus, readable contrast and reduced-motion settings.

## Overview

Lead with noteworthy changes and collection freshness. The existing posture score is secondary and explicitly relative. Map/list selection is linked. Distinguish instrument reports, media activity and market observations with labels and shapes as well as colour.

Controls: period, region, source type and layer. Use individual layers for physical hazards, media activity and market series. Never plot a coarse inferred location as an exact incident site. Non-geographic observations belong in charts or lists.

Cards show a concise finding, evidence count, source diversity where supported, freshness and certainty. Deduplicated reports are not automatically independent sources. Clicking opens the evidence inspector.

## Investigations

Named, persistent workspaces containing scope, saved query, findings, pinned evidence, notes and comparison period. First version uses structured search and existing dossier capabilities; natural-language investigation planning requires a connected AI and is labelled accordingly.

Example: Sudan / last 24 hours. Show reporting changes, relevant physical reports, source coverage and missing evidence. Compare against a supported preceding period. Save the exact query and result references, not just generated prose.

Full-text results distinguish prose headlines from structured GDELT records. Relationship graphs are deferred until relationships have explicit semantics and evidence; co-mention is never shown as causation.

## Watchlists and Sources

Watchlists initially save reusable queries and regions. Background rules and notifications come later, with explicit thresholds, deduplication and source-health gating.

Sources shows last attempt, last success, latest source timestamp, expected cadence, missing slices, lag and collection errors. Backfill jobs expose scope, progress, cancellation and results. Unavailable domains say they have no coverage.

## Time semantics

Historical browsing answers what records concern a period using current knowledge. Knowledge replay answers what this installation had ingested by a cutoff. These are separate modes with distinct labels. Unsupported replay remains unavailable by default; forced diagnostic output must not resemble a verified calm reading.

## Visual language

- Deep ink background; slightly lighter solid surfaces; thin boundaries; restrained cyan selection.
- Warm white body text and readable secondary text. Amber for degraded coverage; red reserved for supported urgent states and errors.
- Sans-serif for headlines and prose; monospace for time, coordinates and numeric measurements.
- Cartographic linework, focused region outlines and sparse technical annotation establish identity.
- Short transitions show selection, incoming updates and job progress. No compulsory boot sequence, continuous ticker or decorative blinking.
- Calm default density with an optional compact mode. Findings and evidence take priority over ornament.

## Sentinel integration

Application capability description plus versioned operations for status, search, evidence and investigations. Long operations return job IDs. Distinguish read capabilities from collection controls and destructive settings. Display jobs initiated by Sentinel in the same UI with their initiator and current state.

Return bounded evidence packets containing status, findings, provenance, timestamps, limitations and continuation references. UI receives fuller results from the same services. The app remains operational when Sentinel disconnects.

## Engine work driven by these screens

1. Correct search/series SQL parameter ordering; validate all query bounds and timestamps.
2. Add a source collection ledger with successful empty windows and missing slices. Repair replay feasibility using expected coverage rather than only surviving event rows. Add bounded GDELT catch-up.
3. Isolate market display records from event scoring; retain proper observation semantics.
4. Establish shared query scope: event-time window, optional knowledge cutoff, region, source and category. Use it consistently across search, series, dossiers and replay.
5. Publish freshness and coverage alongside every result. Add stable evidence references and explicit location precision.
6. Add persistent investigations and saved queries, then jobs with status/progress/cancellation. Handle source deletion/retention when saved evidence is no longer available; archival snapshots are a separately scoped feature.
7. Serve the unified interactive UI through the existing local API. Retain static dashboard export as a separate output. Use a shared snapshot per publication cycle to avoid duplicate analysis and inconsistent views.
8. Add an explicit Sentinel adapter over those same application services, with bounded result serialization and capability permissions.

## Delivery sequence

First: review an interactive visual prototype of Overview and its evidence inspector. Include representative fresh, stale, empty and partial-coverage states; clearly mark fixture data as illustrative. Do not imply the prototype is connected to live sources.

Second: repair query correctness and add freshness/coverage contracts; connect the overview and inspector to real records. Verify that every displayed finding can be traced to evidence.

Third: ship saved investigations, scoped comparisons and time-mode controls. Gate unsupported historical operations.

Fourth: integrate Sentinel operations and visible jobs. Add watchlist automation only once freshness, collection continuity and deduplication are reliable.

## Acceptance checks

- A user can find a region, inspect evidence and return without losing filters.
- A stale feed, zero matching records and confirmed successful empty collection are visibly distinct.
- Historical browsing cannot be mistaken for knowledge replay.
- Every summary retains caveats and evidence references when reduced for Sentinel.
- The same request produces consistent underlying results through UI and Sentinel.
- Core workflows remain available with Sentinel disconnected.
- Windows and a clean installed package can serve the interface and its assets.
- Regression coverage includes entity search, replay gaps, market isolation, stale snapshots and API bounds.

## Open design choices

Proposed default is map-led overview with a persistent change list, and evidence-led investigation pages. Validate this in the prototype before committing to map prominence or frontend technology. Keep the existing Python engine and local API; choose frontend tooling after interaction and packaging requirements are clear.
