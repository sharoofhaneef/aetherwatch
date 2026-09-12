# Handoff prompt — finish Stage B of the Sentinel command surface

Paste everything between the rules below into Codex as the opening message.
It is written to be self-contained: it names the branch, the exact files already
on disk, the contracts they must honour, and the commands that decide whether
the work is done.

---

## ROLE

You are continuing an in-progress front-end build in an existing Python + vanilla-JS
repository. You are not designing the product; the direction is approved and written down.
Your job is to complete two unwritten files so an already-written HTML shell comes alive
against real local data, and to verify it in a browser.

Work directly in the repo. Do not create a parallel prototype, do not introduce a build
step, and do not install npm packages.

## CONTEXT YOU MUST READ BEFORE WRITING CODE

Read these, in this order. They are the authority; this prompt is only a summary of them.

1. `C:\Users\sharo\.claude\plans\so-this-is-my-warm-bubble.md` — the approved plan. The
   section headed **Stages** defines the work; you are finishing **Stage B**. The sections
   **Design tokens**, **Motion and behaviour**, **What the environment is built from** and
   **Verification** are binding constraints, not background.
2. `docs/PLAN-interface.md` — the interface rules. Lines 31, 41, 92 in particular.
3. `docs/PLAN-UNIFICATION.md` — the vocabulary table (evidence / case / assessment / signal /
   source / briefing: use exactly these words in UI copy) and the Stage-0 approval gate.
4. `worldmonitor/web/command/index.html` — the shell you are wiring. **Already written. Do not
   restructure it.** Every element you need already has an `id`; treat that markup as the
   contract for your JavaScript.
5. `worldmonitor/web/shared/tokens.css` — the palette and type tokens. **Already written.
   The only place a colour may be defined.**

Reference stills, for visual language only (direction, not specification — do not transpose
them panel by panel):
- `C:\Users\sharo\Downloads\ChatGPT Image Sep 12, 2026, 06_25_25 PM.png` — the OSINT command
  room that establishes the language: near-black ground, glass panels at different z-depths,
  many small wide-tracked all-caps readouts, light emitted by accents rather than painted on.
- `AVATAR/AVATAR_1.webp` — the Sentinel home screen. Informational only for this task; it is
  the *other* application's IA. Both AVATAR files are translucent with no fully opaque pixel,
  so they only read over a dark ground.

## STATE OF THE BRANCH

Branch: `feature/sentinel-command`. `HEAD` is `bc16861`. Working tree at handoff:

```
 M worldmonitor/api.py                      <- done, verified importable
?? worldmonitor/web/shared/tokens.css       <- done, Stage A complete
?? worldmonitor/web/command/index.html       <- done, 11.5 KB, do not restructure
```

Already finished for you, and verified:

- **Stage A** — `worldmonitor/web/shared/tokens.css`. Ground/surface steps, `--ink/--muted/
  --faint`, `--accent/--accent-hi/--live/--amber/--red`, the three font stacks, the `--s1..--s6`
  scale, severity bands, the certainty ladder, the four data-state colours, per-category
  colours, and a `prefers-reduced-motion` block that neutralises animation globally.
- **`worldmonitor/api.py`** — three additions, all additive, no existing surface touched:
  - `GET /api/digest` serves `CONFIG.digest_path` as parsed JSON.
  - `GET /media/{key}` serves one cached publisher thumbnail; the key is validated against
    `^[0-9a-f]{16}$` rather than joined onto a path, because a cache key arrives from a
    document and a document is not a trusted source of filenames.
  - mounts `/command`, `/shared`, `/static` (the last so the globe reads the existing
    `worldmonitor/web/static/coastlines.json` instead of duplicating 133 KB of geometry).

## YOUR TASK — exactly two files

### 1. `worldmonitor/web/command/style.css`

Style the existing markup. Grid layout: `#topbar` across the top, `#rail` down the left,
`#workspace` filling the rest. The overview view is a three-column grid
(`.col-left` / `.col-centre` / `.col-right`) with `.panel-coverage` spanning full width beneath.

Hard requirements:

- **Zero hex literals.** Every colour is `var(--token)` from `tokens.css`. This is checked:
  `grep -rE "#[0-9a-fA-F]{3,6}" worldmonitor/web/command/` must return nothing. If you need a
  colour that does not exist, add it to `tokens.css` with a comment saying what it means.
- **Mono (`--mono`) is for numbers, time and coordinates only.** `.num` marks those. `--tech`
  for `.panel-h`, labels and nav. `--sans` for prose, `.caveat`, `.note`, briefing bodies.
- **Depth, not decoration.** Panels are `--panel` over `--bg` with a `1px --line` boundary and
  a soft outer shadow. `backdrop-filter` is permitted but must degrade cleanly, because this
  surface will also render inside WebView2 (see Verification 9 in the plan).
- **The four data states must be visibly distinct**, driven off `#shell[data-state="fresh|
  stale|thin|empty"]`. `thin` dims values and shows their label; it never hides them. `empty`
  must never look like an all-clear — say what is missing.
- **Responsive:** collapse to one column under ~1100px; the rail becomes icon-only under
  ~1400px. Keep a 16px minimum side gutter. No horizontal body scroll.
- **Motion:** ambient drift on the globe only; arrival animation for a feed card landing and a
  digit roll for a changed measurement. Ambient and arrival must look different from each
  other — the one rule that survives from the old plan is that *motion must never imply data is
  arriving when it is not.* Everything quiets under `prefers-reduced-motion`, which
  `tokens.css` already handles globally; do not fight it.

### 2. `worldmonitor/web/command/app.js`

Plain global-scope script, `'use strict'`, no modules, no framework, no dependencies. Readable
multi-line code — the existing `prototype/app.js` has 2,681-character lines and is the
anti-pattern to avoid, not a style to match. Escape every interpolated string; a feed is an
untrusted source of text and URLs. Validate every outbound link is `http:`/`https:`.

Endpoints, all on the same origin:

| Call | Use |
|---|---|
| `GET /api/snapshot` | everything on Overview and Signals |
| `GET /api/health` | totals, per-source counts |
| `GET /api/intel/v1/stories?limit=50` | the Cases view |
| `GET /api/intel/v1/sources` | the Sources registry |
| `GET /media/{media_key}` | briefing thumbnails |
| `GET /api/digest` | only to confirm the route answers; Overview does not need it |

Real fields to bind — these are live values as of handoff, so panels start real:

- `posture.index` **54.2**, `posture.level` **HIGH**, `posture.prior_weight` **0.4**,
  `posture.caveat`, `posture.method`, `posture.drivers[]` (`region`, `category`, `z`,
  `severity`). Render the caveat and the 40%-hand-set-prior disclosure as text on the panel,
  not behind a tooltip.
- `hotspots[]`: `region`, `label`, `band`, `combined`, `trend_24h`, `trend_status`. **A `null`
  or non-`ok` `trend_status` renders as "no comparison" — never as `0%`.**
- `briefing.cards[]` for the feed: `kind` (`verdict`/`anomaly`/`ground_truth`/`headline`/
  `limits`), `certainty` (`OBSERVED`/`MEASURED`/`PROVISIONAL` — chip it), `headline`, `body[]`,
  `url`, `outlet`, `media_key`. Show the outlet as attribution beside every photo, and an
  explicit unavailable state when `media_key` is absent or `/media/{key}` 404s.
- `map_points[]` (500 rows): `{lat, lon, severity, category}` only. Colour **by category**, not
  by severity or danger. It carries no `uid`/`title`/`url`, so a point is not clickable — the
  markup already states this in the LOCATION PRECISION note. Do not fake the link.
- `anomalies[]`: `z`, `direction`, `current`, `baseline_mean`, `samples`, `baseline_confidence`,
  `weak`, `note`. **`weak: true` renders dimmed, not hidden.**
- `forecasts[]`: `expected`, `interval`, `direction`, `confidence`, `backtest.skill_vs_naive`.
  The global headline forecast currently scores **-0.012**, i.e. worse than a naive mean. Say
  so in `#forecast-skill`. Never present these as a calibrated forecast.
- `escalation.coverage.regions_scored` is **0** today against `regions_seen: 11`. The panel must
  read **insufficient**, never *nominal*. `escalation.regions[]` exists but is unscored.
- `coverage.collectors[]`: `name`, `last_run`, `last_ok`, `last_error`, `last_count`. 12
  collectors. Colour degraded with `--amber`, error with `--red`.
- Sources registry rows carry `status`, `licence`, `archive_excerpt`, `geography`, `subject`,
  `credentials`, `cadence_s`, `error`. Show licence and archive permission as first-class
  columns; that is a trust surface, not metadata.

Behaviour to implement:

1. **Nav** — `[data-nav]` buttons toggle `#shell[data-view]` and the `hidden` attribute on
   `.view` sections; maintain `aria-current`. Deep-link via `location.hash`.
2. **Clock** — `#clock`, UTC, `HH:MM:SS`, ticking.
3. **Freshness** — from `generated_at`. Compute the state and set `#shell[data-state]`:
   `fresh` under 20 min, `stale` beyond, `thin` when `posture.baseline_maturity < 0.6` or
   `coverage.buckets_populated` is short, `empty` when there is no snapshot. Render the age in
   `#snapshot-age` and the word in `#snapshot-state`.
4. **Sentinel presence** — `#presence` must be a **real probe** of `http://127.0.0.1:8743`,
   with three distinct states: `CONNECTED` / `DISCONNECTED` / `UNREACHABLE`. The existing
   `prototype/index.html:14` hardcodes the string `SENTINEL / DISCONNECTED`; that is the bug
   you are fixing, so do not reproduce it. A cross-origin probe will be opaque — treat a
   resolved opaque response as reachable and a rejection as unreachable, and say which you
   learned. Never claim `CONNECTED` on no evidence.
5. **Globe** — `#globe`, 720×430 viewBox. Orthographic by default, flat on the `[data-proj]`
   toggle. Fetch `/static/coastlines.json` (an array of `[lon,lat]` rings). Drag to rotate with
   inertia, wheel to zoom, slow ambient rotation when idle. Plot only coordinate-bearing points.
   Populate `#globe-legend` from the categories actually present. `#globe-empty` carries the
   empty-state sentence.
6. **Specimen dialog** — `#specimen-open` shows it, `#specimen-close` and Escape hide it.
   `#state-switch` buttons force `#shell[data-state]` for review; **forcing a state must withhold
   real data, never invent placeholder data.** Populate `#swatches` by reading the computed
   value of each token off `:root` so the specimen cannot drift from `tokens.css`.
7. **Failure** — every fetch has an `AbortController` timeout. A failed call leaves its panel
   saying what is unavailable and why. Nothing renders as zero because a request failed.

## PROHIBITED

- Any absolute threat level, any "SITUATION: MONITORING"-style verdict badge, any calibrated
  forecast presented as reliable, any escalation quadrant as a headline.
- Inventing panels from the reference still: no `QUANTUM LAB`, `AI CORE`, `NANO-FLUID
  PROCESSING`, `NEURAL MATRIX`, `VERSION 7.3`, `CLEARANCE LVL 5`, `SECURE NETWORK`,
  `RISK INDEX +12%`, `PREDICTIVE OUTCOMES 62/28/10`, `OP-ORION`/`OP-HELIOS`/`OP-NEXUS`.
- A weather card. It was explicitly cut; the world-state pill in `#topbar` takes that slot.
- Editing `worldmonitor/web/prototype/`, `intelligence/`, `workstation/`, `console.html` or
  `template.html`. Stage B is additive by design so that nothing regresses. Prototype cleanup
  is Stage F and is not your task.
- Adding a colour anywhere but `tokens.css`.

## VERIFY BEFORE YOU REPORT DONE

Run these and paste the real output. Do not claim a check passed without showing it.

```powershell
# 1. No colour outside the token file
grep -rE "#[0-9a-fA-F]{3,6}" worldmonitor/web/command/    # expect: no matches

# 2. Engine tests still pass (pytest is NOT installed; run the scripts directly)
$env:PYTHONPATH="."
.venv\Scripts\python.exe tests\test_digest.py
.venv\Scripts\python.exe tests\test_intelligence.py
.venv\Scripts\python.exe tests\test_replay.py
.venv\Scripts\python.exe tests\test_research_api.py
.venv\Scripts\python.exe tests\test_workstation.py

# 3. Serve and exercise the new routes
.venv\Scripts\python.exe -m worldmonitor.cli serve      # or: uvicorn worldmonitor.api:app --port 8788
curl.exe -s 127.0.0.1:8788/api/digest | python -c "import json,sys; d=json.load(sys.stdin); print(len(d['text']), 'chars of text')"
# expect ~1179 chars — if `text` is missing, something truncated it and that is the bug
curl.exe -s -o NUL -w "%{http_code}`n" 127.0.0.1:8788/command/
```

Then open `http://127.0.0.1:8788/command/` in a browser and confirm, by looking:

1. Posture reads **54.2 / HIGH** with its relative-dial caveat and the 40% prior disclosure
   both visible as text.
2. Africa shows **+41.2** as its 24h trend; any region whose `trend_status` is not `ok` reads
   "no comparison" and not `0%`.
3. The feed shows real headlines with publisher thumbnails and outlet attribution, and a
   labelled unavailable state where a thumbnail is missing.
4. Escalation reads **insufficient**, with `regions_scored: 0` of `regions_seen: 11` stated.
5. The forecast panel states the **-0.012** skill score plainly.
6. All four data states are visibly distinct through the specimen switch, `weak` anomalies are
   dimmed rather than absent, and no empty panel reads as an all-clear.
7. With a deliberately stale snapshot, nothing animates in a way that suggests live arrival.
8. The browser console is clean — no errors, no failed requests other than a 404 you have
   handled deliberately.

## COMMIT

One commit on `feature/sentinel-command`. Conventional-commit subject in the imperative, body
explaining *why* the surface is additive and what remains (Stages C–F). End the message with:

```
Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>
```

## WHEN YOU FINISH

Report: the files you wrote with their sizes, the verification output, each of the eight visual
checks with pass/fail, and anything in the plan you could not satisfy with the reason. If a
constraint in this prompt conflicts with the plan file, the **plan file wins** — say which
conflict you found rather than choosing silently.

---

## What comes after Stage B, so you do not start it by accident

- **C — Her.** Launch sequence and persistent avatar presence, in Sentinel's frontend
  (`C:\Users\sharo\local-ai-chat`), on the existing pure-CSS reactor. Not this repo.
- **D — Real geography.** True coordinates per source; resolve the `map_points` identity gap so
  a point can open its evidence; RSS stays regional.
- **E — The wiring.** The `world_state` tool in Sentinel's `backend/tools.py`, the heartbeat
  warnings, and the 2,800-token input-budget measurement. `/api/digest` is already done.
- **F — Cleanup.** The orphaned `renderMatrixSelection` drill-down at `prototype/app.js:68`, and
  retiring the three stacked `:root` palettes in `prototype/style.css:1,13,35` while preserving
  the obsidian layer's structural rules (matrix, evidence photo, media queries), which are still
  load-bearing even though its palette is dead.
