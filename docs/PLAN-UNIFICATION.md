# AETHERWATCH — unification plan

**Status: approved, not started.** Written 2026-09-12 on branch
`feature/evidence-workstation` at `72c777f`. This supersedes the *scope* (not the content) of
`PLAN-interface.md`, which specified this shell and was never executed.

This document is the tracker. **Update the stage table and append to the change log below as
work lands**, the same way `EVIDENCE-WORKSTATION-BUILD-LOG.md` records its sessions. A later
session should be able to read this file alone and know exactly where the work stopped.

## Stage status

| stage | what | status |
|---|---|---|
| 0 | Design canvas — approval gate | ☐ not started |
| 1 | Wiring and correctness (worker, single build, bake, clustering, dead panels) | ☐ not started |
| 2 | `/api/v2` unified read layer (`query.py`, `api_v2.py`) | ☐ not started |
| 3 | Shared tokens + application shell (`web/shared/`, `web/shell/`) | ☐ not started |
| 4 | Re-home the five surfaces as workspaces | ☐ not started |
| 5 | Vocabulary, docs, tests | ☐ not started |

Mark a stage ☑ only when its slice of the **Verification** section at the foot of this
document passes. Partial work stays ☐ with a note in the change log saying what landed.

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
| **APIs** | New thin `/api/v2/*` read layer delegating to existing engines. Three old routers stay registered and untouched. |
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
2. **The workstation worker has never run.** `api.serve()` (`api.py:189-206`) calls
   `intelligence.bootstrap` + `publish` but never `workstation.maintenance`; `cli._cmd_once`
   has the same gap. Live DB: `ws_worker_runs` = **0 rows**, so `/api/workstation/v1/health`
   returns `not_running` permanently.
3. **The baked dashboard is stale and unreachable.** `once` and `backfill` publish the snapshot
   but never bake. On disk: `snapshot.json` Sep 12, `dashboard.html` Sep 6. No route serves it.
4. **Two panels report on nothing reachable.** `workstation.archive_evidence`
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
  unrelated same-category items stay separate. Ship with `worldmonitor index --reconcile`
  guidance so existing history regroups.
- **Unreachable code and misleading panels** — give `archive_evidence` a CLI entry point or
  stop reporting `archive_status` at `/health`; delete `publish_briefing` or wire it up. Have
  `workstation_analytics.analyze(kind='dyads')` distinguish "no coded rows in this window yet"
  from "unavailable", so a young corpus does not read as a defect.
- **`ws_records` growth** — stop appending a full briefing copy twice per tick; store the
  delivery with a reference plus a hash, or collapse `prepared`/`published` into one record.

### Stage 2 — The unified read layer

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

### Stage 3 — Shared tokens and the shell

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
| Overview | `web/prototype/app.js` map + `template.html` posture/hotspots, reading `/api/v2/overview` |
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
- Update `pyproject.toml` `[tool.setuptools.package-data]` for `web/shared/*` and `web/shell/*`
  (and drop the removed directories), or the installed package ships without assets.

### Stage 5 — Vocabulary, docs, tests

- Apply the vocabulary table across every user-facing string.
- `README.md`: replace "Three front ends" with the single application; keep the CLI and the
  static export documented. Update `docs/INTELLIGENCE.md` route references.
- New `docs/PLAN-interface.md` status line: implemented, with what was and was not built.
- Tests: shell routing is JS, so cover the seam in Python — `/api/v2/*` bounds and delegation,
  the redirects, and the clustering regression.

---

## Verification

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v      # all five suites stay green
.venv\Scripts\python.exe -m worldmonitor.cli once              # now also bakes + runs maintenance
.venv\Scripts\python.exe -m worldmonitor.cli serve --collect   # http://127.0.0.1:8788/
```

Then check, in the browser and against the DB:

1. **Worker runs.** `SELECT count(*) FROM ws_worker_runs` > 0 after `serve` startup; the
   Investigate workspace no longer says `not_running`.
2. **Cases are real.** `SELECT count(*) FROM (SELECT story_id FROM intel_membership WHERE until IS NULL GROUP BY story_id HAVING count(*)>1)`
   is materially above the current 164, and spot-checked groups are genuinely the same event.
3. **One analysis per tick.** Log a build counter for one `run --cycles 2`; the analyzer runs
   once per tick, not twice.
4. **Fresh bake.** `data/dashboard.html` mtime tracks `data/snapshot.json` after `once`.
5. **Navigation.** From Overview reach Daily, Investigate and back with the browser back button;
   copy a case URL, open it in a new tab, land on the same case. No dead ends.
6. **One theme.** `grep -rE "#[0-9a-fA-F]{6}" worldmonitor/web/shell worldmonitor/web/shared`
   returns hits only inside `tokens.css`.
7. **One cutoff.** Setting the knowledge cutoff once changes Overview, Daily and Investigate
   together.
8. **Old links survive.** `/preview/`, `/research`, `/intelligence`, `/workstation` redirect
   rather than 404.
9. Screenshot Overview and Investigate at 1440px and at 400px to confirm the responsive rules.
