# AETHERWATCH — absorption plan

**Status: written 2026-09-13 on `feature/sentinel-command` at `fdabfcd`. Not started.**

This plans the retirement of the five legacy front-end surfaces into `/command`. It supersedes
the *sequencing* (not the content) of `PLAN-UNIFICATION.md` Stage 4, which assumed a `/api/v2`
layer and a `web/shell/` directory that were never built.

A new session should read, in order: this file, then
`~/.claude/plans/so-this-is-my-warm-bubble.md` for the design direction.

## Stage status

| stage | what | status |
|---|---|---|
| A0 | Secure what exists — push, clean the review records, correct the record | ◐ 2026-09-13 — pushed and corrected; the migration is built and rehearsed but **not applied**, and one branch deletion is outstanding |
| A1 | Close the cheap gaps; retire nothing | ☐ not started |
| A2 | Absorb `/preview` | ☐ not started |
| A3 | Absorb `/` and `/intelligence` | ☐ not started |
| A4 | Absorb `/research` | ☐ not started |
| A5 | Absorb `/workstation` | ☐ not started |
| A6 | Vocabulary, docs, tests | ☐ not started |

Mark a stage ☑ only when its exit criterion below passes. Partial work stays ☐ with a note
saying what landed.

## The governing rule

**A surface may only be redirected once its capabilities are reachable elsewhere and verified
against live data.** Never on the assumption that `/command` is close enough. Measured
2026-09-13: `/command` reaches **6 of the backend's 36 data routes**.

| surface | built | routes | covered | what retiring it would delete today |
|---|---|---|---|---|
| `/preview` (`web/prototype/`) | 09-11 | 4 | partly | search + facets, activity timeline, saved evidence + export, connection matrix |
| `/` + `/intelligence` (`web/intelligence/`) | 09-11 | 8 | Sources only | Daily briefing, Patterns, Watchlist, knowledge cutoff |
| `/research` (`web/console.html`) | 09-04 | 9 | none | entity dossiers, compare, framing, spikes, corroboration |
| `/workstation` (`web/workstation/`) | 09-12 | 11 | none | case files, evidence inspector, the append model, watches, graph, analytics, paginated search, time travel |
| `/command` (`web/command/`) | 09-12 | 6 | — | *is the target* |

`/preview` is the **closest** surface to retirable, not the furthest: its unique value is four
bounded features. `/workstation` and `/research` are nowhere near it.

---

## A0 — Secure what exists

Not absorption. Must happen first; every later stage raises the cost of leaving it undone.

- Push `feature/sentinel-command`. Ten commits — every warm-bubble stage B–F — exist on one
  disk with no remote. `master` and `origin/master` are both at `bc16861`.
- Clean the orphaned review records. `ws_records` holds 76,218 rows of which **76,186 are
  `review`**, against 152,480 dependency edges, spanning 2026-09-12 11:51 → 2026-09-13 16:59.
  The `correction_reviews` fix (`dd9292a`) stops new ones; nothing removes these. Scope the
  migration to that window, delete the dependency edges with the records, and report counts
  before and after rather than deleting silently.
- Correct `PLAN-UNIFICATION.md`: its header still says "approved, not started" and its stage
  table marks Stage 3 (shared tokens + shell) ☐ when `web/shared/tokens.css` exists and
  `/command` is that shell. Mark Stage 2 (`/api/v2`) **abandoned**, with the reason — `/command`
  reads the three existing API generations directly, and `query.py` / `api_v2.py` were never
  written.
- Move the governing plan into the repo so direction is version-controlled.
- Delete `feature/evidence-workstation`, local and remote. It is identical to `master`.

**Exit:** `origin/feature/sentinel-command` resolves; review records back to their pre-bug order
of magnitude; the in-repo stage table matches what is actually built.

### A0 as executed — 2026-09-13

| item | state |
|---|---|
| Push `feature/sentinel-command` | ☑ done — `origin/feature/sentinel-command` resolves at `089def2`. **Eleven** commits, not ten: the plan was written at `fdabfcd` and its own commit is the eleventh |
| Clean the orphaned review records | ◐ **built and rehearsed, not applied.** `worldmonitor cleanup-reviews [--apply]`, `worldmonitor/workstation_cleanup.py`, recorded in `docs/VERIFY-review-cleanup.md`. Awaiting owner approval on the live database |
| Correct `PLAN-UNIFICATION.md` | ☑ done — Stage 2 marked **abandoned** with the reason, Stage 3 marked **◐ partly built** with a piece-by-piece table, header status corrected, change-log entry appended, and the stale `web/shell/` and `/api/v2` references through the body marked or repointed |
| Move the governing plan into the repo | ☑ done — `docs/PLAN-SENTINEL.md`, with a stage-status table it never had; `~/.claude/plans/so-this-is-my-warm-bubble.md` is now a stub pointing at it |
| Delete `feature/evidence-workstation` | ☐ **outstanding** — verified safe (local, remote, `master` and `origin/master` are all `bc16861`; `git log master..feature/evidence-workstation` is empty, so nothing is lost) but the deletion was refused by a tool permission guard. Owner to run it |

**Two corrections to A0's own text, from doing it:**

- **The migration must not be scoped by date.** A0 says to scope it to the marker window on the
  assumption that day one's 39 markers were the honest pre-bug count. They were not — 33 of those
  39 already target other markers, so the compounding began inside the first pass and only 6 of
  them are genuine. The criterion is structural: a marker whose `target` is itself a `review` is
  one the fixed walk can never produce again. That is 76,156 of 76,186, every one of them inside
  A0's window. See `docs/VERIFY-review-cleanup.md`.
- **A backup step was added**, on by default, using SQLite's online backup API rather than
  copying the file — this database is in WAL mode with a server normally holding it open, so the
  existing `data/backups/` convention of copying `db`/`-wal`/`-shm` side by side can capture the
  three at different instants.

**And one hazard A0 does not mention:** a uvicorn process has been listening on 8788 since
`17:59:59`, which is *before* `dd9292a` was committed at `20:18`. It is running the pre-fix
`correction_reviews`. It has already taken its one `_warm_up` pass and has written nothing since
`17:59:28`, but **restarting it on that code after the cleanup would amplify again**. Restart it
on the current tree around applying the migration.

## A1 — Close the cheap gaps, retire nothing

- Add `/export/dashboard.html` and link it from Overview as a static export. `data/dashboard.html`
  is freshly baked and served by no route.
- Decide the four orphaned engine routes: `/api/brief`, `/api/escalation`, `/api/leadlag`,
  `/api/replay` are called by no front-end. All four are reachable from the CLI, so this is
  finished engine work that was never surfaced. Surface them or document them as CLI-only in the
  README — either is fine; silence is not.

**Exit:** no route defined in `api.py` is unreachable from both the UI and the documentation.

## A2 — Absorb `/preview`

The cheapest real absorption, and the one that proves the pattern.

- Full-text search over `/api/search` with source, category and region facets.
- Activity timeline over `/api/series`, with bucket selection.
- Saved evidence — the reading list, its 200-record cap, JSON export.
- The connection matrix, carrying over the drill-down guard from
  `docs/VERIFY-prototype-cleanup.md` (a selection must be dropped when its cell is no longer
  drawn, and kept when it is).
- Redirect `/preview/`; delete `web/prototype/`; update `pyproject.toml` package-data.

**Exit:** all four work in `/command` against live data; `/preview/` 302s rather than 404s; the
installed package still ships its assets.

## A3 — Absorb `/` and `/intelligence`

Briefing, patterns and watchlist are ordinary work. The knowledge cutoff is not — it threads
through every view at once and is the most structural piece of the absorption. `/api/event/{uid}`
already accepts an `at` parameter that `/command` never passes: the backend is ready, the surface
is not.

- Daily briefing, Patterns, Watchlist views.
- The knowledge-cutoff control, applied across Overview, Signals, Cases and Sources together.
- Redirect `/` and `/intelligence`.

**Exit:** `PLAN-UNIFICATION.md` verification item 9 passes — setting the cutoff once changes every
view together.

## A4 — Absorb `/research`

Six research functions with no equivalent anywhere in `/command`. This is where the warm-bubble
plan's existing requirement — Research built **with a subject layer above the Aetherwatch views**
— stops being forward-looking and becomes load-bearing.

- Entity dossier, two-entity comparison, publisher-group framing, spikes, corroboration.
- Decide whether lead/lag gets a UI or stays CLI-only (see A1).
- Redirect `/research`; delete `web/console.html`.

**Exit:** every function reachable from `console.html` today is reachable in `/command`, under a
named subject.

## A5 — Absorb `/workstation`

The largest stage, and the only one that introduces writing to `/command`.

**Read this first.** Beyond review markers and 32 deliveries, `ws_records` contains **zero**
claims, assessments, followups or watches. The derivation model has never been used in
production, so there is no real data to test a port against. Fixtures come first, not last.

- Build fixtures for a full derivation chain before porting anything.
- Read path: case queue, tabbed case files, evidence inspector with archive excerpts, dependency
  graph, the three analytics modes (`dyads`, `amplification`, `divergence`), paginated search.
- Write path: the append model — claim, assessment, followup, review — plus watches and their
  update notifications.
- Redirect `/workstation`; delete `web/workstation/`.

**Exit:** a claim → assessment → delivery chain can be created in `/command` and read back with
its dependencies intact; verification item 7 passes (no dead ends; a copied case URL opens the
same case).

## A6 — Vocabulary, docs, tests

This is `PLAN-UNIFICATION.md` Stage 5, unchanged in content.

- Apply the vocabulary table across every user-facing string.
- `README.md`: replace "Three front ends" with the single application; keep the CLI and the static
  export documented. Update `docs/INTELLIGENCE.md` route references.
- Cover the seam in Python: the redirects, and the clustering regression.
- Backfill tests for `narrative` and `entities`, which carry real logic and have none.

**Exit:** verification item 10 passes — `/preview/`, `/research`, `/intelligence` and
`/workstation` redirect rather than 404. `web/template.html` **stays**; the standalone export is
deliberate per README and PLAN-interface item 7.

---

## Audit findings behind this plan

Measured 2026-09-13 against `fdabfcd`. Full report published as an artifact; the load-bearing
findings are reproduced here so the plan stands alone.

| # | finding | severity |
|---|---|---|
| F1 | Ten commits (warm-bubble B–F) exist only on local `feature/sentinel-command`; no remote | urgent |
| F2 | 76,186 orphaned `review` records and 152,480 dependency edges remain after the fix | urgent |
| F3 | The derivation model has never been used — zero claims, assessments, followups, watches | degraded |
| F4 | The governing plan is outside version control; `PLAN-UNIFICATION.md` misreports its own status | degraded |
| F5 | `/api/v2` was designed in full and silently abandoned; the plan still instructs it | degraded |
| F6 | Four engine routes have no UI: `brief`, `escalation`, `leadlag`, `replay` (all CLI-reachable) | note |
| F7 | `data/dashboard.html` is freshly baked and served by no route | note |
| F8 | No test imports `narrative`, `entities`, `dossier`, `priors`, `tui`, `daemon` | note |

What is working, re-measured against `PLAN-UNIFICATION.md` Stage 1's own targets — every one has
held or improved since sign-off with no further intervention:

| check | at sign-off (12 Sep) | today |
|---|---|---|
| `ws_worker_runs` | 0 → 1 | 27 |
| headline cases holding >1 evidence | 27 → 92 → 130 | 200 |
| seismic singletons / multi-evidence | 2,148 / 74 | 2,189 / 79 |
| bake freshness (dashboard vs snapshot) | both 12 Sep 12:51 | both 13 Sep 16:26 |
| raw hex outside `tokens.css` in the new surface | — | 0 |

## The sequencing decision

A0–A6 and the warm-bubble plan's remaining stages — G (`Knowledge` on graphify), H
(`Automation`), I (`Projects`) — compete for the same hours. Absorption makes what exists
coherent; G–I make the product larger. **A0 is not optional either way.** Everything after it is
an owner decision about whether to consolidate or extend next, and this plan does not assume the
answer.
