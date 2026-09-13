# AETHERWATCH — unification plan

**Status: partly built, and partly abandoned. Corrected 2026-09-13 — see the stage table.**
Written 2026-09-12 on branch `feature/evidence-workstation` at `72c777f`. This supersedes the
*scope* (not the content) of `PLAN-interface.md`, which specified this shell and was never
executed.

This document is the tracker. **Update the stage table and append to the change log below as
work lands**, the same way `EVIDENCE-WORKSTATION-BUILD-LOG.md` records its sessions. A later
session should be able to read this file alone and know exactly where the work stopped.

**Sequencing from Stage 4 onward is superseded by `PLAN-ABSORPTION.md`**, which re-plans the
retirement of the five surfaces around what was actually built — a `/command` shell reading the
three existing API generations directly — rather than around the `/api/v2` layer this document
assumed. The *content* of Stage 5 is unchanged and is carried there as A6.

## Stage status

| stage | what | status |
|---|---|---|
| 0 | Design canvas — approval gate | ☐ not started — superseded by `PLAN-SENTINEL.md`, whose reference art served as the approval gate |
| 1 | Wiring and correctness (worker, single build, bake, clustering, dead panels) | ☑ done 2026-09-12 |
| 2 | `/api/v2` unified read layer (`query.py`, `api_v2.py`) | ✗ **abandoned** 2026-09-12 — do not build |
| 3 | Shared tokens + application shell (`web/shared/`, `web/shell/`) | ◐ **partly built** 2026-09-12/13 as `web/shared/tokens.css` + `web/command/` |
| 4 | Re-home the five surfaces as workspaces | ☐ not started — re-planned as `PLAN-ABSORPTION.md` A2–A5 |
| 5 | Vocabulary, docs, tests | ☐ not started — carried to `PLAN-ABSORPTION.md` A6 |

Mark a stage ☑ only when its slice of the **Verification** section at the foot of this
document passes. Partial work stays ◐ with a note in the change log saying exactly what landed
and what did not; ☐ must mean nothing was built, or the table lies to the next reader.

### Stage 2 — abandoned, with the reason

`worldmonitor/query.py` and `worldmonitor/api_v2.py` were specified in full below and **never
written**. Verified 2026-09-13: neither file exists, and no `/api/v2` route is registered in
`api.py`. This was a deliberate abandonment, not an oversight.

The reason: `/command` reads the three existing API generations directly — `/api/*`,
`/api/intel/v1/*` and `/api/workstation/v1/*` — and that turned out to be enough. A delegation-
only router would have added a fourth generation of URLs, a second name for every route, and a
migration for the four surfaces still on the old ones, in exchange for a scope parser that one
consumer needed. The shared-scope problem Stage 2 existed to solve is real, but it is a
*front-end* problem here, and it is solved in `PLAN-ABSORPTION.md` A3 by threading one knowledge
cutoff through the views — the backend already accepts `at` on the routes that matter.

**The Stage 2 section that remains below is kept for the record, not as an instruction.** Do not
build it.

### Stage 3 — what actually landed

| piece | state |
|---|---|
| `web/shared/tokens.css` | ☑ built, mounted at `/shared`, and the only place a colour is defined in the new surface (0 raw hex outside it) |
| The shell | ☑ built — as `web/command/`, mounted at `/command`, **not** `web/shell/` at `/` |
| Left nav | ◐ four views (Overview · Signals · Cases · Sources), not the six named below |
| Masthead | ◐ identity and collection freshness; no global search, no compact toggle |
| Right inspector | ✗ not built as one shared component |
| Bottom time control | ✗ not built — this is the Stage 3 piece with the most left in it, and it is `PLAN-ABSORPTION.md` A3's hardest item |
| A real router | ✗ `app.js:522,556` switches views on `location.hash`; there is no `pushState`, so cases and filters are still not linkable |

The naming difference is not cosmetic: a reader looking for `web/shell/` at `/` finds four
legacy surfaces instead and can easily conclude the shell was never built. It was. It is
`/command`.

## Baseline measurements — 2026-09-12, before any change

These are the numbers the verification steps compare against. Re-measure, do not trust.

| measure | value | source |
|---|---|---|
| `ws_worker_runs` rows | **0** | `workstation.maintenance` has never run against this DB |
| `intel_stories` total | 4,755 | |
| stories holding >1 evidence row | **164** (4,591 hold exactly one) | the clustering defect |
| `intel_evidence` / `ws_fts` | 5,521 / 5,521 | |
| `events` / `events_fts` | 71,886 / 71,886 | |
| `ws_records` | 2 (both `delivery`) | |
| `events` with `actor1_code` set | 443 of 71,886 | coded going forward only; no backfill exists |
| analyzer runs per daemon tick | **2** | `write_snapshot` then `bake` both call `snapshot.build` |
| `data/snapshot.json` mtime | 12 Sep 01:47 | |
| `data/dashboard.html` mtime | **6 Sep** | `once`/`backfill` never bake |
| distinct `--bg` values across surfaces | 5 | |
| distinct accent/"cyan" values | 4 | |

## Change log

*(append newest last; one entry per session, stating what landed, what was verified, and what
was deliberately left)*

- **2026-09-12** — Plan written and approved. No code changed.
- **2026-09-12** — **Stage 1 landed.** `maintenance` now runs from `api.serve()` and
  `cli once`; `daemon.tick` guards intelligence and the workstation worker separately, builds
  the snapshot once and passes it to the bake; `once` and `backfill` bake. Clustering replaced
  with rare-anchor + containment over a new `intel_token_df` table, plus
  `worldmonitor index --regroup` for history and `worldmonitor archive` for the archive panel.
  `publish_briefing` deleted; dyads distinguishes a young corpus from an uncodable one; the
  `published` delivery record carries a hash rather than a second copy of the briefing.
  Verified on the live corpus: `ws_worker_runs` 0 → 1, seismic multi-evidence 73 → 74 (no
  over-merge), `dashboard.html` now tracks `snapshot.json`, one `snapshot.build` per tick, all
  suites green. **Left deliberately:** the design-canvas approval gate (Stage 0) and its palette
  decision, and the route serving the baked export (Stage 4).
- **2026-09-12** — Grouping recalibrated twice more (see D1): a **jaccard floor of .30** under
  containment, which broke the 7-report 9/11 bridge case down to 2 genuine anniversary pieces;
  and **identical-fingerprint grouping within one publisher**, which restored the hazard
  repeat-alert grouping the publisher rule had fragmented. Re-measured from the pre-change
  baseline: headline multi-evidence **27 → 93**, seismic **73 → 74** (singletons 2,150 → 2,148),
  wildfire 49/271 with the 127-report Mozambique alert case intact, 112 of 5,521 rows moved, 32
  skipped as assessed, 0 as edited. 33 tests green. **Two residues on the live database:** the
  9/11 case was already merged at 8 reports under the pre-floor gate and a merge-only pass cannot
  undo it (use the analyst split, or restore and re-run); and 81 fingerprints still sit across
  multiple cases because re-notifications more than 2 days apart fall outside the ±2-day window.
  Both are consequences of the GDACS decision above, not wiring faults.
- **2026-09-13 — the record corrected, nothing built.** This file had reported itself as
  "approved, not started" since it was written, while its own table marked Stage 1 done and two
  further stages had been built or abandoned without an entry here. Corrected against the working
  tree at `089def2`: **Stage 2 marked abandoned** — `query.py` and `api_v2.py` do not exist and
  no `/api/v2` route is registered, because `/command` reads the three existing API generations
  directly; **Stage 3 marked partly built** — `web/shared/tokens.css` exists and is mounted at
  `/shared`, and the shell exists as `web/command/` at `/command` rather than `web/shell/` at
  `/`, with the inspector, the time control and a real router still unbuilt. A **◐ partly**
  marker was added to the convention, because a partial stage left at ☐ is what produced this
  misreport. Sequencing from Stage 4 onward now lives in `PLAN-ABSORPTION.md`; Stage 5's content
  is carried there unchanged as A6. **Verified, not assumed:** `ls worldmonitor/query.py
  worldmonitor/api_v2.py` → neither exists; `grep '/api/v2' worldmonitor/api.py` → no match;
  `worldmonitor/web/shared/tokens.css` present; `api.py:326-327` mounts `/command` and `/shared`;
  `web/command/app.js:522,556` switches on `location.hash` with no `pushState`. No code changed
  and all six suites stayed green at 180 checks.

---

## Context

Live-testing the project feels like "3 different things stitched together — no continuation
of theme or workflow." That reading is correct, and it is structural rather than cosmetic.

The repo grew in four phases (`docs/PLAN-features.md` → `PLAN-platform.md` →
`PLAN-interface.md` → `INTELLIGENCE.md` → `EVIDENCE-WORKSTATION-BUILD-LOG.md`). Each phase
shipped a **whole new front end with its own palette, own vocabulary and own API
generation**, and no phase retired or absorbed the one before it. The engines underneath are
sound; the product surface is five parallel apps over one database.

`docs/PLAN-interface.md` already specifies the fix — a single application shell with left
navigation, a shared inspector, one time control, and a defined visual language. It was
written, agreed, and never executed. **This plan executes it**, and fixes the four places
where the workflow is actually broken rather than merely inconsistent.

Intended outcome: one application. One theme, one vocabulary, one search, one knowledge-cutoff
control, real URLs and a working back button — with the world overview as home and first-class
doorways into Daily impact and the Evidence workstation.

---

## Decisions taken

| | |
|---|---|
| **Structure** | One shell. Overview is home. Daily and Investigate are nav items, not exits. |
| **APIs** | ~~New thin `/api/v2/*` read layer delegating to existing engines.~~ **Abandoned** — the shell reads the three existing routers directly, and they stay registered and untouched. |
| **Clustering** | Fix it — retune `intelligence.ingest` grouping so cases hold multiple sources. |
| **Design** | Publish a design canvas for approval **before** implementing. |

---

## Diagnosis — the evidence

### A. Five surfaces, five design systems

| | `/` intelligence | `/preview/` | `/workstation` | `/research` | `dashboard.html` |
|---|---|---|---|---|---|
| bg | `#0b141b` | `#070e15` | `#eef1ed` **(light)** | `#05080c` | `#04070b` |
| accent | `#89dbd3` | `#7ce2e4` | `#086653` green | `#35e0d8` | `#35e0d8` |
| border token | `--border` | `--line` | `--line` | `--edge` | `--edge` |
| muted token | `--muted` | `--muted` | `--muted` | `--dim` | `--dim` |
| body font | Segoe UI 16px | Segoe UI Var 13px | system-ui 15px | JetBrains Mono 13px | JetBrains Mono 13px |
| radius | 5px | 3/4px | 3/4/5px | 0 | 0 |

No shared stylesheet exists — `web/static/` holds only `coastlines.json` and `world.geojson`.
`web/prototype/style.css` carries ~90 raw hex literals against 7 custom properties. The
workstation is the only light and only green surface, and its light/dark switch is mislabelled
"Presentation: Analyst / Operations".

### B. Navigation is broken, not just sparse

- `web/prototype/index.html:10` — the only outbound link on `/preview/` reads
  `Open research console ↗` and points at `/`, which serves the **intelligence app**
  (`api.py:47-49`). Wrong name, wrong destination, new tab.
- `web/console.html` has **no link out**. `/research` is a dead end.
- `data/dashboard.html` has **no route** — nothing in `api.py` serves it.
- `workstation/app.js:18` calls the app its own brand-link points at "the **legacy**
  intelligence workspace"; that app's sidebar (`intelligence/index.html:14`) lists the
  workstation as a peer.
- `intelligence/index.html:12-22` mixes in-page view `<button>`s and full-page `<a>`s in one
  identically-styled list, so a workspace switch and a page navigation look identical.
- **No URL state anywhere.** `/research` reads `?tab=&entity=&q=` at boot
  (`console.html:346-371`) but never calls `pushState`, so it desyncs on first click. Nothing
  is linkable; the back button is inert on every surface.

### C. One object, many names

`intel_stories.id` **is** the workstation's `case_id` — there is no `ws_cases` table.
`workstation/app.js:33` proves it: it takes `state.case.id`, POSTs it to `/api/intel/v1/edits`
as `story_id`, and renders the returned `story_id` back as a case.

Also: evidence/report/record/item/hit/event for one row; assessment/observation/claim/verdict/card
for one judgement; anomaly/spike/divergence/pattern for one z-score; collector/source/feed/signal
layer for one collector. "Evidence inspector" is the literal heading on three surfaces with three
different contents. "Briefing" names three unrelated payloads that coexist in one snapshot.
Categories are 18 options in the workstation, 6 "signal layers" in the prototype, 13 colors in the
dashboard — three subsets of one taxonomy.

### D. Four genuine workflow breaks

1. **Every case is a single headline.** `intelligence.ingest:82-99` groups only on
   `len(words & other) >= 4 and jaccard >= .8`. Cross-outlet headlines rarely exceed ~0.45
   jaccard, so the gate effectively never fires: **4,591 of 4,755 `intel_stories` hold exactly
   one evidence row.** Cases, merge/split, the graph and corroboration all have nothing to work on.
   *Refined 2026-09-12:* only **2,110** of those singletons are `headline`. The rest are hazard
   observations (2,150 seismic, 272 wildfire, 59 other) where one evidence row **is** one real
   event and a singleton is correct — so the global count is the wrong success metric, and
   driving it down would reward over-merging earthquakes. Measure within `headline`.
   The fix that shipped: containment over the shorter title (`len(a&b)/min(|a|,|b|)`) in place of
   jaccard, gated on at least one **rare anchor** — a token in ≤1% of indexed titles — and on the
   two reports coming from **different publishers**. Corroboration is two outlets agreeing, not
   one templated feed emitting twice; measured on this corpus the publisher rule alone takes
   seismic groupings from 1,720 to 4, and those 4 are USGS and GDACS describing one quake.
   Two further calibrations followed on 2026-09-12:
   - **A jaccard floor of .30 underneath containment.** Containment divides by the *shorter*
     title, so a six-token headline scored .67 against anything sharing four words: one such
     title (`Al-Qaida: 25 Years After 9/11`) bridged the anniversary coverage, the WTC rebuild
     and a CIA release into one 7-report case. Those bridges score .21-.27 jaccard where genuine
     cross-outlet pairs score .31-.45, so the floor removes them and keeps every real pair —
     better than requiring three anchors, which broke the chain but cost 9 correct merges.
   - **Identical wording groups within one publisher; nothing less does.** The publisher rule
     alone fragmented hazard feeds: GDACS re-emits an alert under a *fresh uid* every time, so
     the dedupe path never catches it and repeat notifications each became their own case
     (wildfire singletons 272 → 463). Grouping on an exact `intel_evidence.fingerprint` match —
     the digest of the sorted token set, already stored — restores it.
     **Decided 2026-09-12, keep them grouped.** Worth recording why it is a decision and not a
     fact: GDACS country-level titles ("Green forest fire notification in Australia", 127 rows
     across 20 days) carry no per-fire identifier in `raw` — only `alert`, `event_type`,
     `current` — so nothing in the corpus can establish whether they are one ongoing fire or a
     hundred different ones. Grouping them asserts an identity the evidence does not support;
     leaving them apart puts ~380 near-identical singletons in the queue. The owner chose
     grouping, which is also what the rule before this change did. If a per-fire identifier ever
     reaches `raw`, group on that instead and this paragraph stops applying.
2. **The workstation worker never ran.** ~~`api.serve()` calls `intelligence.bootstrap` +
   `publish` but never `workstation.maintenance`; `cli._cmd_once` has the same gap.~~
   *Corrected 2026-09-12 while implementing:* `daemon.tick` and `daemon.run` **did** already
   call `maintenance`. The gap was `api.serve()` (`api.py:189-206`) and `cli._cmd_once` only;
   `ws_worker_runs` was 0 because the daemon had never been run against this database. Both
   entry points now call it, and the shared `try` in `tick` was split so a `bootstrap` failure
   cannot skip the worker.
4. **The baked dashboard is stale and unreachable.** `once` and `backfill` publish the snapshot
   but never bake. On disk: `snapshot.json` Sep 12, `dashboard.html` Sep 6. No route serves it.
5. **Two panels report on nothing reachable.** `workstation.archive_evidence`
   (`workstation.py:480`) has no CLI command and no route — only `tests/test_workstation.py:80`
   calls it — yet `archive_status` is reported at `/health`, so the UI reports on an archive
   nothing can fill. `workstation.publish_briefing` (`workstation.py:451`) has **zero callers**
   anywhere. Separately, the dyads panel is *thin, not dead*: `actor1_code`/`actor2_code` are in
   `cameo.CAMEO_COLUMNS` and are populated by `collectors/gdelt.py:125-126` going forward (443
   rows carry them today), but historical rows are NULL by design and no backfill exists, so the
   panel looks broken when it is merely young and never says so.

### E. Three API generations over one database

Flat `/api/*` (read by `/preview/` + `/research`), `/api/intel/v1/*` (read by `/`),
`/api/workstation/v1/*` (read by `/workstation`). Only one call crosses a boundary, by
hand-rolled `fetch` bypassing its own helper (`workstation/app.js:33`).

### F. Duplicated engine logic (why surfaces disagree)

4 tokenizers (`entities.extract`, `intelligence.tokens`, `research._tokens`,
`workstation.extract_followups`); 4 z-score implementations (`analyzer.Series.stats`,
`escalation._mean_std`, `workstation_analytics.standardized`, `intel_patterns.patterns:61`);
2 Pearsons; 2 FTS indexes over the same headlines (`events_fts`, `ws_fts`); 5 ways to say
"baseline too thin"; 2 watch systems whose writers share the name `evaluate_watches`.

*Not in scope to collapse now* — recorded so the shell does not add a fifth of each.

### G. Two costs worth fixing while here

- `daemon.tick` runs the **full analysis twice per 60s tick**: `write_snapshot` builds it
  (`snapshot.py:144`), then `bake_dashboard` → `web/render.py:59` calls `build` again.
- `snapshot.write` appends 2 immutable `ws_records` per tick; the table has a no-delete trigger
  (`workstation_schema.py:47-49`) and is excluded from `store.prune` — ~2,880 undeletable
  rows/day, each holding a full copy of the briefing block.

---

## The design language

One token file, derived from `docs/PLAN-interface.md`'s stated visual language ("deep ink
background; slightly lighter solid surfaces; thin boundaries; restrained cyan selection; warm
white body text; amber for degraded coverage; red reserved for supported urgent states").

```css
/* worldmonitor/web/shared/tokens.css — the only place a color is defined */
:root{
  color-scheme:dark;
  --bg:#070d12; --panel:#0e1720; --raised:#14212c; --line:#1e3340;
  --ink:#e6eef3; --muted:#8fa3b0; --faint:#5d7180;
  --accent:#5fd4d0;          /* selection + interactive ONLY */
  --amber:#e0b070;           /* degraded coverage, thin baseline */
  --red:#e06a70;             /* urgent + error ONLY */
  --sans:"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
  --mono:"JetBrains Mono",ui-monospace,Consolas,monospace;
  --s1:4px; --s2:8px; --s3:12px; --s4:16px; --s5:24px; --s6:32px;
  --r:4px;                   /* one radius */
}
```

Rules the shell holds to:
- **Sans for prose, mono for time, coordinates and numeric measurements.** Nothing else is mono.
- **Severity bands** (`NOMINAL…CRITICAL`) keep the dashboard's 5-step scale, promoted into
  `tokens.css` so `template.html` and `tui.py` stop being the only agreeing pair.
- Amber and red are **semantic**, never decorative. `--accent` never means "bad".
- Calm default density with a compact toggle, per PLAN-interface. No boot sequence, no ticker,
  no blinking in the shell (the baked `dashboard.html` export keeps its theatrics — it is a
  poster, and README's rule already allows the display layer that latitude).

### Vocabulary — one word per thing, everywhere

| use | retire |
|---|---|
| **evidence** — one retained report with provenance | report, record, item, hit |
| **case** — a group of evidence | story *(UI only; `intel_stories` table keeps its name)* |
| **assessment** — a judgement about a case | observation, verdict, card |
| **signal** — a measured deviation | anomaly, spike, divergence, pattern |
| **source** — a collector or outlet | feed, signal layer, collection network |
| **briefing** — the daily human briefing **only** | (workstation's → "sentinel packet"; narrative's → "dashboard cards") |

---

## Plan of work

### Stage 0 — Design canvas (approval gate)

Publish a design canvas showing: Overview, Investigate (queue/case/inspector), Daily impact, the
four data states (fresh · stale · thin · empty), and the type/spacing/palette specimen. Nothing
is implemented until this is approved.

### Stage 1 — Wiring and correctness

Independent of the UI, and the shell needs the data it produces.

- **`worldmonitor/api.py` `serve()`** — call `workstation.maintenance(store())` alongside
  `intelligence.bootstrap`/`publish`. Same in **`cli.py` `_cmd_once`**, which should also bake.
- **`worldmonitor/daemon.py` `tick()`** — build the snapshot once: call `build_snapshot` (already
  imported, `daemon.py:13`), pass the doc to `write_snapshot` and then to
  `bake_dashboard(..., snapshot=doc)`. Requires adding a `doc: dict | None = None` parameter to
  `snapshot.write` (`snapshot.py:144`); `web.render.bake` already accepts `snapshot=`.
  Halves the per-tick analysis cost.
- **`daemon.tick:83-90`** — split the single `try` so a failure in `bootstrap`/`publish` no longer
  silently skips `maintenance`.
- **Clustering, `intelligence.ingest:82-99`** — keep the guards (same category, region, country,
  ±2 days) and the `.1` ambiguity margin, which `docs/INTELLIGENCE.md` states deliberately. Replace
  the raw-jaccard gate with a rarity-weighted overlap so differently-worded reports of one event
  group, while unrelated items sharing common words do not. Add a regression test in
  `tests/test_intelligence.py` asserting a multi-outlet event forms one case and that two
  unrelated same-category items stay separate. ~~Ship with `worldmonitor index --reconcile` guidance so
  existing history regroups.~~ *Corrected 2026-09-12:* `--reconcile` repairs `events_fts` and
  entity rows only (`store.py:425`), and `bootstrap` skips anything already in
  `intel_evidence`, so retuning the gate reaches **new arrivals only**. History needs the new
  `worldmonitor index --regroup`, which re-scores indexed evidence and rewrites membership
  append-only. It is merge-only and skips evidence an analyst has edited (a bulk rewrite would
  strand `edit_membership`'s undo precondition) or whose case carries an assessment or watch.
- **Unreachable code and misleading panels** — give `archive_evidence` a CLI entry point or
  stop reporting `archive_status` at `/health`; delete `publish_briefing` or wire it up. Have
  `workstation_analytics.analyze(kind='dyads')` distinguish "no coded rows in this window yet"
  from "unavailable", so a young corpus does not read as a defect.
- **`ws_records` growth** — stop appending a full briefing copy twice per tick; store the
  delivery with a reference plus a hash, ~~or collapse `prepared`/`published` into one record~~.
  *Corrected 2026-09-12:* collapsing them is not available. The two-phase pair **is** the
  failed-write detector — `tests/test_workstation.py:115-121` asserts a failed `os.replace`
  leaves the record at `prepared`. Done the other way: `prepared` keeps the block, `published`
  carries `block_sha256` (905 → 130 bytes), and nothing anywhere read the block off a
  delivery record.

### Stage 2 — The unified read layer — ✗ ABANDONED, DO NOT BUILD

> **Abandoned 2026-09-12; recorded 2026-09-13.** Neither file below was written and no `/api/v2`
> route exists. `/command` reads the three existing API generations directly. This section is
> retained as the record of a decision, not as an instruction — see *Stage 2 — abandoned, with
> the reason* near the top of this document.

- **`worldmonitor/query.py`** (new) — a `QueryScope` dataclass carrying the one shared scope
  PLAN-interface item 4 names: event-time window, optional knowledge cutoff, region, source,
  category. One parser, one set of bounds, reused by every v2 route.
- **`worldmonitor/api_v2.py`** (new) — `APIRouter(prefix='/api/v2')`, **delegation only, no new
  analysis**:

  | route | delegates to |
  |---|---|
  | `/overview` | `snapshot.read` + `escalation.analyze_escalation` |
  | `/search` | `research.search` / `workstation.search` |
  | `/cases/{id}` | `workstation.case_file` |
  | `/evidence/{id}` | `workstation.evidence_detail` |
  | `/briefing` | `intelligence.briefing` |
  | `/patterns` | `intel_patterns.patterns` |
  | `/watches` | `intelligence.watches` |
  | `/sources` | `source_registry.coverage` + `official_sources.directory` |
  | `/series` | `research.series` |

  Reuse `intel_api.cutoff` and `intel_api.local_write` rather than re-implementing them.
  Mutations continue to go to the existing versioned routers.
- Register in `api.py` beside the existing two routers. **Old routes are not touched**, so
  `tests/test_research_api.py`, `test_intelligence.py` and `test_workstation.py` keep passing.

### Stage 3 — Shared tokens and the shell — ◐ PARTLY BUILT

> **Built 2026-09-12/13 under different names.** `web/shared/tokens.css` landed as specified.
> The shell landed as **`web/command/` at `/command`**, not `web/shell/` at `/`. The inspector,
> the bottom time control and the `pushState` router below are still unbuilt; see *Stage 3 —
> what actually landed* near the top of this document for the piece-by-piece state.

- **`worldmonitor/web/shared/tokens.css`** (new) — the token file above; the only place a color,
  font, radius or spacing step is defined.
- **`worldmonitor/web/shell/`** (new) — `index.html`, `shell.css`, `shell.js`:
  - masthead (identity, global search, collection freshness, compact toggle)
  - left nav: Overview · Daily · Investigate · Patterns · Watchlist · Sources
  - centre workspace host, right inspector (collapsible, one component for all workspaces)
  - bottom time control: live ↔ knowledge cutoff, one control for the whole app, replacing the
    three separate cutoff inputs
  - **a real router**: `history.pushState`, `/overview`, `/investigate/case/{id}`,
    `/daily?location=GB`. Back/forward work; cases and filters are linkable.
- Responsive per PLAN-interface: below ~900px the inspector becomes a drawer and columns stack.
  Keyboard reachable throughout, visible focus, honours `prefers-reduced-motion`.

### Stage 4 — Re-home the surfaces as workspaces

Port the existing view logic into shell workspaces, keeping behaviour and adopting the shared
inspector, search and time control. No engine logic moves.

| workspace | from |
|---|---|
| Overview | `web/prototype/app.js` map + `template.html` posture/hotspots, reading ~~`/api/v2/overview`~~ `/api/snapshot` + `/api/escalation` (v2 abandoned) |
| Daily | `web/intelligence/app.js` briefing view |
| Investigate | `web/workstation/app.js` queue/case/graph + `web/console.html` search, entity, compare, framing, spikes, dossier |
| Patterns · Watchlist · Sources | `web/intelligence/app.js` remaining views + workstation source health |

- `api.py`: serve the shell at `/`; **redirect** `/preview/`, `/research`, `/intelligence` and
  `/workstation` to their workspace URLs so existing links and bookmarks survive.
- Add a route for the baked export (e.g. `/export/dashboard.html`) so it stops being unreachable,
  and link it from Overview as "static export".
- Delete `web/prototype/`, `web/intelligence/`, `web/workstation/`, `web/console.html` only once
  their workspaces are verified; `web/template.html` **stays** — the standalone export is
  deliberate per README and PLAN-interface item 7.
- Update `pyproject.toml` `[tool.setuptools.package-data]` for `web/shared/*` and `web/command/*`
  (and drop the removed directories), or the installed package ships without assets.

### Stage 5 — Vocabulary, docs, tests

- Apply the vocabulary table across every user-facing string.
- `README.md`: replace "Three front ends" with the single application; keep the CLI and the
  static export documented. Update `docs/INTELLIGENCE.md` route references.
- New `docs/PLAN-interface.md` status line: implemented, with what was and was not built.
- Tests: shell routing is JS, so cover the seam in Python — ~~`/api/v2/*` bounds and delegation~~
  (abandoned), the redirects, and the clustering regression.

---

## Verification

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v      # all five suites stay green
.venv\Scripts\python.exe -m worldmonitor.cli once              # now also bakes + runs maintenance
.venv\Scripts\python.exe -m worldmonitor.cli index --regroup   # re-group evidence already indexed
.venv\Scripts\python.exe -m worldmonitor.cli serve --collect   # http://127.0.0.1:8788/
```

Then check, in the browser and against the DB. Stage 1's slice is steps 1-6, all of which
passed on 2026-09-12; steps 7-11 belong to Stages 3 and 4 and are still open.

1. **Worker runs.** `SELECT count(*) FROM ws_worker_runs` > 0 after `once` and after `serve`
   startup; the Investigate workspace no longer says `not_running`. *Result: 0 → 1, finished,
   no error.*
2. **Cases are real**, measured on the population that has the defect — `headline`, not the
   global count (see D1). Headline cases holding >1 evidence row rise materially from **27**,
   and spot-checked groups are genuinely the same event. *Result: 92 after `--regroup`, 130
   after one live `once`; 10 of the first 11 groups are one event from 3-6 independent outlets.*
3. **Hazards did not over-merge.** Seismic singletons stay near 2,150 and seismic multi-evidence
   cases near 73; a large drop is a regression, not a win. *Result: 2,148 and 74.*
4. **Analyst work survives `--regroup`.** Assessed cases keep their evidence and the skip counts
   are reported rather than inferred. *Result: 28 assessed cases intact; 115 rows moved, 32
   skipped as assessed, 0 as edited, 105 cases left empty and retained as history.*
5. **One analysis per tick.** A build counter over one tick shows the analyzer running once, not
   twice. *Result: 1.*
6. **Fresh bake, and records stopped doubling.** `data/dashboard.html` mtime tracks
   `data/snapshot.json` after `once`, and the `published` delivery record no longer contains a
   `block`. *Result: both 12 Sep 12:51 (was 6 Sep vs 12 Sep); published record 905 → 130 bytes.*
7. **Navigation.** From Overview reach Daily, Investigate and back with the browser back button;
   copy a case URL, open it in a new tab, land on the same case. No dead ends.
8. **One theme.** `grep -rE "#[0-9a-fA-F]{6}" worldmonitor/web/command worldmonitor/web/shared`
   returns hits only inside `tokens.css`. *(Path corrected 2026-09-13: the shell is `web/command/`.
   Passing as of `fdabfcd` — 0 raw hex outside `tokens.css`.)*
9. **One cutoff.** Setting the knowledge cutoff once changes Overview, Daily and Investigate
   together.
10. **Old links survive.** `/preview/`, `/research`, `/intelligence`, `/workstation` redirect
    rather than 404.
11. Screenshot Overview and Investigate at 1440px and at 400px to confirm the responsive rules.
