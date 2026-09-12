# Evidence workstation build log

## 2026-09-12 — Superseded entry (kept for history; see correction below)

The entry originally filed for this date claimed that Python could not run and that
the evidence/source, retrieval, analytics, memory/Sentinel, workstation, constellation
and end-to-end stages were "not implemented by this patch". Both claims were wrong by
the time work stopped: the session continued past that note and left the workstation
implemented, and the interpreter is functional. It is corrected, not deleted, below.

Accurate from that entry: digest schema version 2 adds the producer's escalation `weak`
flag to the existing `thin` qualification; text budget overflow removes whole measurement
blocks and never slices a qualification; direct `check()` scenarios were added for
weakness and warning overflow; CRLF was preserved in modified existing files.

## 2026-09-12 — Handoff picked up; suite green, corpus migrated

Runtime blocker resolved. `.venv/Scripts/python.exe` reports Python 3.12.10 and its base
interpreter is present, so the "provide a working interpreter" gate is closed. No runtime
or dependencies were downloaded.

State found: the workstation stages *were* implemented (`workstation.py`,
`workstation_schema.py`, `workstation_api.py`, `workstation_analytics.py`,
`workstation_cli.py`, `official_sources.py`, `web/workstation/`, two test scripts), with
API router, static mount, CLI subcommands, daemon maintenance hook and packaging wired.
None of it had ever been executed.

Defect found and fixed — nondeterministic record ordering:
- `records()` ordered by `created DESC,id`, but `id` is a fresh `uuid.uuid4().hex`. Among
  records sharing a `created` timestamp a random UUID decided which was "most recent".
- `snapshot.write()` appends a `prepared` delivery, writes the file, then appends
  `published`. Under a frozen clock both share a timestamp, so the failed-write assertion
  read an arbitrary one.
- Fixed to `created DESC,rowid DESC`, matching the convention already used by the
  version-selection subquery and the delivery lookup in the same module. The
  previous-version lookup in `append()` was given the same tie-break for consistency.
- Evidence: before the fix the suite was green in 4 of 6 runs; after it, 6 of 6.
- `search()` ordering was deliberately left unchanged: it tie-breaks on a stored
  `intel_evidence.id`, so it is already stable and pagination is not at risk.

Verification (all run, all exit 0):
- `tests/test_workstation.py` — 58 checks, green on 6 consecutive runs.
- `tests/test_digest.py`, `test_intelligence.py`, `test_replay.py`, `test_research_api.py`.

Benchmark (`tests/benchmark_workstation.py`, synthetic data in a temporary directory;
the live store was not written). 1,000,000 rows, 144.2 s load, Windows-11-10.0.26100,
Python 3.12.10. Warm maxima: case_open 11.155 ms, ordinary_search 7.912 ms,
common_term_search 9.729 ms, graph 18.541 ms; `targets_met` true. Timings were
essentially flat from 200,000 to 1,000,000 rows. As the script itself records, these are
backend timings only: browser interaction latency must be measured separately, and the
synthetic title and membership distributions are not a retrieval-quality evaluation.
These numbers say nothing about real-corpus retrieval quality.

Corpus migration applied. `data/events.db` was copied raw beforehand — not via
`workstation backup`, which opens a `Store` and would itself have migrated — to
`data/backups/events.db.pre-workstation-20260912T013617` (with `-wal`/`-shm`); that copy
verifies `integrity_check ok` at 71,071 / 5,237 / 4,567 rows and is the rollback path.
Migration took 0.39 s. After it: `integrity_check ok`; `events`, `intel_evidence`,
`intel_stories` and `intel_membership` counts unchanged; 12 `ws_` tables present; `events`
carries `actor1_code` and `actor2_code`; `ws_fts` backfilled all 5,237 evidence rows;
`ws_migrations` at version 1; `ws_records` empty as expected.

Read checks against real data: `workstation briefing` returned a real case packet within
budget (871 of 1,200 tokens) with its qualifications intact; `workstation sources`
returned the directory; `/workstation/`, `/api/workstation/v1/search`,
`/api/workstation/v1/briefing`, `/intelligence/` and `/research` all served 200; FTS
search over the live corpus returned real hits (earthquake 14, fire 50, flood 50) with
previews drawn from retained text.

Known and deliberate: existing corpus rows keep `actor1_code`/`actor2_code` NULL. GDELT
Actor1Code/Actor2Code are read going forward only, and the suite asserts that historical
actor *names* are never coerced into codes, so dyad analytics covers newly ingested events
only. No backfill was invented.

Not verified at the time of this entry: no live source validation and no Sentinel
consumption validation have occurred; no source activation, remote exposure or default UI
switch was made. The `workstation sources` output showed the GDELT collector failing with
a 404 on a 2026-09-11 slice; that was pre-existing and is addressed in the entry below.

## 2026-09-12 — GDELT collector 404 fixed; one live collection run

`lastupdate.txt` announces a slice a couple of minutes before the CDN serves the zip, so
the announced URL can 404 when the collector asks for it. Evidence that this is a
publishing race and not a missing slice: the failing URL (`20260911221500`, requested at
22:11 UTC) serves 200 now at 65,038 bytes; local time is within 1.7 s of GDELT's own
`Date` header, so no clock skew; and twelve consecutive probes of `lastupdate.txt` plus
the zip it names all returned 200, with the announced stamp consistently 2-4 minutes ahead
of wall clock.

Impact was total rather than partial: `lastupdate.txt` exposes only the newest slice, so a
single 404 failed the entire run. The one GDELT run on record had failed exactly this way,
which is why the corpus had collected nothing since 2026-09-11.

Fix: on a 404 for the announced slice, fall back to the newest slice actually published,
walking back up to an hour, and carry a `Batch` warning so the fallback appears in the run
history instead of passing silently. The announced stamp is left unrecorded so backfill
still fills it. Scope was kept deliberately narrow — only 404 is caught, so a 500, a
timeout or an exhausted fallback still fails the run loudly. `fetch_slice` and the backfill
path were not touched; backfill already skips individual bad slices.

Verified: normal live collect returned 523 events; a simulated 404 on the announced slice
fell back to the previous slice (720 events) and emitted the warning; an injected 500 still
propagated; an all-404 CDN still raised; a malformed stamp yields no fallback candidates.
All five test scripts still pass.

One live collection cycle was then run (`worldmonitor once`) — this *is* a collector sweep,
so the previous entry's "no collector sweep" statement no longer holds. GDELT now records
`ok=1`, 523 fetched, 523 new, no error, with the newest event at 2026-09-12 00:45 UTC. 443
rows now carry real CAMEO codes and dyad analytics returns real pairs. Unrelated and
untouched: `uk_flood` timed out during that same cycle, a pre-existing condition.
