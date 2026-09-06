# AETHERWATCH — feature plan (research/search phase)

Written 2026-09-04. Goal for this phase: make the monitor a **tool worth poking at by hand**,
before any sentinel consumer is built. Everything here is scoped by what the data can
actually support today, not by what sounds good.

---

## Ground truth: what the corpus really is

Verified against `data/events.db` on 2026-09-04.

| source | rows | span | usable content |
|---|---|---|---|
| gdelt | 115,522 | **2.1 days** (Sep 2 21:30 → Sep 5 00:00) | structured CAMEO fields, no prose |
| usgs | 2,301 | 30 days | magnitude/location ground truth |
| rss | 1,144 | 30 days | **real prose headlines**, outlet identity |
| gdacs | 702 | 28 days | hazard severity ground truth |
| eonet | 115 | 29 days | open natural hazards |
| polymarket / markets / iss / swpc | <100 | hours–days | display / niche |

Three facts that reorganize the plan:

1. **GDELT titles are synthesized, not headlines.** They read
   `EMPLOYEE -> n/a [CAMEO 111] @ Illinois, United States`. So FTS5 search, `framing()`,
   and `_tokens()` are running over template text for 96% of the corpus. Full-text search
   is a *1,144-row RSS feature*, not a 116k-row feature. Say so in the UI.
2. **The good GDELT columns survived into `raw`, unindexed.** Every row carries
   `{"root","quad","goldstein","tone","mentions","sources","actor1","actor2"}`.
   QuadClass mix is already rich: 55,812 verbal-coop / 31,414 **material-conflict** /
   15,534 verbal-conflict / 12,762 material-coop. This is the underused seam.
3. **GDELT history is 2.1 days.** Every `baseline_days=7.0` default in `spikes()` and
   `entity_profile()` is currently comparing against a mostly-empty baseline. Anything
   history-dependent is *blocked pending backfill*, not broken.

Also: `outlet` entities number exactly 1,136 — outlets exist only on RSS rows. So
`corroboration()` and all cross-publisher/funding-type comparison run on **<1% of the
corpus**. Keep them; label them.

**A denominator bias is already baked into the corpus.** `collectors/gdelt.py:93` drops
`diplomacy`/`cooperation` rows with `mentions < 5` at ingest. So the stored quad mix is not
GDELT's true mix — cooperative chatter is under-represented by construction. The filter is
constant across every tick, so *deviation over time* stays valid; the *absolute level* does
not. Never publish stored material-share as "the world's material-conflict rate".

---

## Step 0 — Field promotion (enabler, blocks 2/3/4/5) — **DONE 2026-09-04**

Promote the `raw` JSON fields to real columns. Not a footnote — a migration.

- `ALTER TABLE events ADD COLUMN` × 8: `quad INTEGER, root TEXT, goldstein REAL,
  tone REAL, mentions INTEGER, num_sources INTEGER, actor1 TEXT, actor2 TEXT`.
- **`root` must be TEXT.** CAMEO roots are zero-padded (`020`, `043`, `036`) and the
  collector already calls `.zfill(2)`. An INTEGER column silently maps `020` → `20` and
  destroys code identity. Step 7 (`cameo_root` predicate) and Step 3 (country/org filter)
  both depend on it.
- **CAST explicitly in the backfill UPDATE.** The raw JSON is mixed-typed:
  `"quad":"3"` is a string while `goldstein` is a number and `mentions` arrives as `8.0`.
  Do not rely on column affinity to sort this out.
- Backfill 115k rows from `raw` via **rowid watermark** loop (per
  `feedback-worldmonitor`: never anti-join against a large table here).
- Populate them in `collectors/gdelt.py` going forward, so new rows need no backfill.
- Index `(region, ts, quad)` and `(actor1, ts)`.
- Schema version bump + idempotent migration guard, since the daemon is live and must not
  crash-loop on a half-migrated DB. **Two units hold the DB** — stop both
  `worldmonitor.service` *and* `worldmonitor-console.service`, migrate, restart both.

Everything below assumes this is done first.

---

## Step 1 — Selective GDELT backfill (unblocks all baselines)

Static 15-min exports are resumable (`fetched_slices` already tracks them), so this is
mechanical. **Storage is the constraint:** ~55,000 gdelt rows/day at ~1 KB/row ≈ 60 MB/day.
The DB is already 125 MB for 2 days.

| target | rows | approx DB |
|---|---|---|
| 90 days, unfiltered | ~5.0 M | ~5.4 GB — **reject** |
| 30 days, unfiltered | ~1.65 M | ~1.8 GB — heavy but viable |
| 30 days, `quad IN (3,4)` or `mentions >= 5` | ~600 k | ~700 MB — **poisons Step 2** |

**A conflict filter cannot be used for any window Step 2 reads as a baseline.** Step 2
scores `material_share = count(quad=4)/count(*)`. Backfill only `quad IN (3,4)` and the
historical denominator becomes quad3+quad4, giving material_share ≈ 31414/46948 ≈ **0.67**,
while live buckets compute quad4/all ≈ **0.27**. Every live bucket would then read as a
huge de-escalation against a fabricated baseline. `mentions >= 5` fails the same way —
conflict events draw more mentions, so it biases the numerator too, and it truncates the
low-mention tail that Step 4 needs.

**Invariant: any window used as an escalation baseline must have an unbiased quad
denominator.**

Two ways to satisfy it — pick one, don't mix silently:

- **A. Unfiltered 30 days.** ~1.8 GB. Simple, and every feature below just works.
- **B. Tiered.** Keep full rows for a recent window (say 7 days), and for older slices
  store only a per-(slice, region, category, quad) **counts table**. Denominators stay
  recoverable at full fidelity, rows do not. Costs a second code path in the analyzer.

Recommend **B** if disk matters, **A** if it doesn't. Either way: record which mode
produced each slice in `fetched_slices` so a later re-pull is distinguishable from a gap,
and always write slice markers for backfilled slices, or pruning permanently poisons the
window.

---

## Step 2 — The escalation axis ("heat vs light") ★ headline feature — **DONE 2026-09-04**

The scar in `feedback-worldmonitor` says it plainly: *GDELT is a media-density feed, not an
instability feed.* Every score in `analyzer.py` today is volume deviation, and volume
cannot separate **more coverage** from **worse events**.

QuadClass and Goldstein are an orthogonal axis that can.

- Per (region, 15-min bucket): `material_share = count(quad=4)/count(*)`,
  `mean_goldstein`, `mean_tone`.
- Score each region on **two** independent z-axes:
  - **attention** = existing volume deviation
  - **escalation** = deviation of material_share + inverted Goldstein trajectory
- Plot the quadrants:

  | | low attention | high attention |
  |---|---|---|
  | **high escalation** | **Escalating quietly** ← the interesting cell | **Crisis** |
  | **low escalation** | Quiet | **Media storm** (loud, verbal, not material) |

- Verbal→material *rotation* is the alert condition, independent of whether total volume
  moved at all. That is a thing the current model structurally cannot see.
- Ship as: `worldmonitor escalate`, `/api/escalation`, and a 2-D scatter panel on the
  dashboard replacing nothing (added alongside the existing posture bar).
- Honesty rules carried over: anchor to the last **complete** bucket; damp by regional
  volume share; tag cells with tiny denominators `weak` instead of surfacing them.

**Orthogonality is partial, and the plan must respect that.** Verified in
`collectors/gdelt.py:41-91`: `category` is derived from the CAMEO root code via
`_ROOT_CATEGORY`, and QuadClass is a function of the same taxonomy. So `material_share`
computed *within* `category='conflict'` is partly tautological. Therefore:

- Score escalation **per region across all categories**, not per (region, category).
- Note that `severity` already keys on `quadclass == "4"`
  (`collectors/gdelt.py:77`), so escalation and the existing severity term overlap —
  the new axis must be built from quad *mix shift over time*, not from raw severity,
  or it restates what the posture index already contains.

What stays genuinely orthogonal to volume: the **rotation** of the mix (verbal→material)
and the Goldstein trajectory within a region, both measured against that region's own
history.

---

## Step 3 — Actor dyad graph

`actor1 -> actor2 [CAMEO]` is a directed edge. 115k rows is a real graph, and this is the
single most *playable* feature in the list.

- Aggregate dyads per window: volume, mean Goldstein, material share.
- **Dyad novelty**: pairs with no occurrence in the prior baseline window. New actor pairs
  appearing with material-conflict codes is a genuinely different alert than volume spike.
- Queries: `worldmonitor dyads --actor RUS --days 7`, top dyads by Goldstein-weighted
  volume, "who acts on X" vs "who X acts on" (direction matters and is free here).
- **Normalize by corpus-wide rate change from day one.** The 3→37 RSS-feed incident is the
  precedent: without it, the next collector added makes every dyad on earth "spike".
- Caveat to print in the output: CAMEO actor codes are coarse and noisy
  (`EMPLOYEE`, `SCHOOL`, `COMMUNITY` are real actor1 values). Filter to country/org codes
  for the headline view, keep the raw view behind a flag.

---

## Step 4 — Amplification ratio (mentions ÷ sources)

GDELT gives both `NumMentions` and `NumSources` per event. The ratio is free and means
something honest:

- **high mentions / low sources** → a story being pushed hard by few outlets — amplification
  signature.
- **low mentions / high sources** → broad independent pickup — consensus signature.

Per-region and per-dyad amplification, tracked as its own series. This is a media-behaviour
metric, and it should be labelled as one — it says nothing about whether the event is true
or important, only about how the coverage is shaped. Cheap to compute, available on all
115k rows, and not something the volume model can express.

---

## Step 5 — Neglect detector (ground truth vs media)

Physical feeds (usgs, gdacs, eonet) are **not** shaped by newsroom attention. Media volume
is. The gap between them is measurable.

- Per region: hazard severity index from gdacs/usgs/eonet vs GDELT media volume for the
  same window, both z-scored against their own baselines.
- High hazard + low media = **under-covered event**. Low hazard + high media = attention
  without a physical driver.
- Small denominators here (gdacs 702 rows, eonet 115) — this is a **coarse, regional**
  signal only, never per-country. Say that in the output rather than implying precision.
- Requires Step 1 backfill so both sides have comparable history.

---

## Step 6 — Replay / time-scrub (cheap, high value)

`analyze()` already takes `now: float | None`. So historical recomputation is nearly free.

- `worldmonitor replay --at <iso>` → recompute the full snapshot as of a past instant.
- `worldmonitor web --at <iso>` → bake a dashboard for that moment.
- Console gets a time slider that re-fetches `/api/snapshot?at=...`.
- Bonus: this is the honest substrate for later backtesting — the model gets scored on what
  it would have said, not on a retrofit.
- **Filter on `ingested`, not `ts`.** Events carry both event time (`ts`) and insert time
  (`ingested`). A faithful as-of recompute is `WHERE ingested <= at`; filtering on `ts`
  hands the model rows that had not arrived yet. That is lookahead bias — the same class of
  error as the confidence-from-window-length scar, in a new costume.
- Consequence to state in the output, not hide: **backfilled GDELT rows all share one
  `ingested` cluster**, so replay to an instant before that cluster is structurally
  impossible for GDELT. Refuse it and say why.
- Guard: refuse `--at` inside the retention window's ragged edge, and refuse timestamps
  before a source's `min(ingested)` rather than silently rendering a fake lull.

---

## Step 7 — Structured search (fixes the search tool premise)

Today `/api/search` is FTS over titles. For 96% of rows that is CAMEO template text.

- Extend the search API with structured predicates: `quad`, `goldstein_max/min`,
  `actor`, `cameo_root`, `mentions_min`, `country`.
- Console gets two visibly distinct modes: **prose search** (RSS, 1.1k rows, labelled with
  its true corpus size) and **structured search** (GDELT, 115k rows).
- Never blend both into one result count without saying which substrate each hit came from —
  that would repeat the "window length as confidence" error in a new costume.

---

## Step 8 — Watchboard (saved queries)

Small, and the thing that makes it fun to come back to.

- Persist named queries (`watches` table: name, kind, params JSON, created).
- Console renders one row per watch: current count, sparkline over the window, delta vs
  baseline.
- Works for any of the above query types, so it compounds with Steps 2–5.

---

## Sequencing

```
Step 0 (field promotion)  ──┬── Step 2 (escalation axis) ★
                            ├── Step 3 (dyad graph)
                            ├── Step 4 (amplification)
                            └── Step 7 (structured search)
Step 1 (30d filtered backfill) ──┬── unblocks baselines for 2/3/4
                                 └── Step 5 (neglect detector)
Step 6 (replay) — independent, do whenever
Step 8 (watchboard) — last, wraps the rest
```

Suggested first cut: **0 → 2 → 1 → 3**. Step 0 is a day's work at most, Step 2 is the
feature that changes what the tool can say, and Step 1 running in the background while
Step 2 is built means the baselines are ready when the scoring is.

## Standing rules these must obey

Carried from `feedback-worldmonitor`, non-negotiable:

- Never report window length or sample count as confidence.
- Anchor to the last complete bucket.
- Normalize every new rate metric by corpus-composition change.
- Tag tiny-denominator findings `weak` rather than surfacing them.
- Verify with `grep -n "    def "` after any slice-based file surgery.
- Never `pkill -f <pattern>` from the agent shell — it matches its own command line.

---

## Build log

**Step 0 done 2026-09-04.** `cameo.py` holds `columns_from_raw`, called by both the live
insert path and `Store.backfill_cameo` so the two can never parse a payload differently.
8 columns added; `worldmonitor migrate` backfilled 119,910 rows in 4s and then built the
indexes. Verified by exact equality against the raw JSON: quad histogram matches
(1:55812 / 2:12762 / 3:15534 / 4:31414), zero NULLs on GDELT rows, zero mismatches across
quad/goldstein/mentions/num_sources/actor1, zero populated non-GDELT rows. The only
deliberate divergence is `actor2`, where empty string normalizes to NULL.

**Step 2 done 2026-09-04.** `escalation.py`, surfaced as `worldmonitor escalate`,
`/api/escalation`, `snapshot.escalation` (schema_version 2) and a dashboard scatter panel.

Two defects found by probing rather than by reasoning, both now fixed and recorded in
`feedback-worldmonitor`:

1. **The poller misses GDELT slices.** Hours in the live window held 4, 3 and 1 slices.
   A 1-slice hour is a collection gap and looks identical to a region going quiet, which
   was pushing every region's volume z negative. The volume axis now reads only fully
   collected hours and reports `null` otherwise; the mix ratio uses every hour with a real
   denominator, since a slice's composition does not depend on how many slices arrived.
2. **Slice completeness was being counted per region**, which measures regional sparsity,
   not collection. Counted globally per hour now.

Known limits shipped in the output rather than hidden: the volume baseline is a flat 48h
window, so `gdelt_attention_z` still carries GDELT's hour-of-day cycle. Hour-of-day
baselining needs more history than the current 2.1-day GDELT span — Step 1 unlocks it.

First live reading: E_ASIA `escalating_quietly`, material share 0.41 against a 0.22
baseline while volume fell (z -0.91). Flagged `weak` — 56 events in the hour, and the
next hour fell back to 0.13. The weak tag is doing its job.

**Briefing layer done 2026-09-04.** Out-of-plan work — it is not one of the eight steps
above. `narrative.py` turns the analysis blocks into an analyst's briefing and `media.py`
caches wire thumbnails for it. Nothing in it is model-generated: every sentence is a
template, and which template is chosen is decided by the certainty fields the analyzer and
the escalation model already publish. Three-level vocabulary printed on the page itself —
OBSERVED (an instrument or agency reported it), MEASURED (a statistic with history behind
it), PROVISIONAL (the arithmetic ran, the denominator did not earn it). A thin reading is
grammatically incapable of sounding confident, which is the whole point: a briefing that
said "E Asia is escalating" off 56 events would be worse than no briefing, because it
would be believed.

Four defects found while landing it, all of them wiring rather than analysis:

1. **`@register("rss")` was decorating `_image`, not `collect`.** The image extractor was
   inserted between the decorator and the function it was meant to register, so the
   registry mapped `rss` to a one-argument helper. The running daemon held the pre-edit
   module and kept collecting, which hid it completely — the next restart would have
   failed the RSS collector on every sweep with a TypeError, and taken the briefing's wire
   cards with it. Grep the decorator line, not just the `def` line, after inserting a
   function into a collector module.
2. **The whole media path had no call site.** `media.harvest`, `media.prune` and
   `store.set_rss_images` were written and reachable by nobody, so the cache stayed empty,
   `media_key` was never set, and the image branch was dead. `harvest` now runs in
   `Daemon.tick` ahead of the snapshot write (bounded, failure-isolated), `prune` runs in
   the existing 6-hourly retention block, and `worldmonitor media [--backfill]` gives
   `set_rss_images` a caller — it re-reads the feeds and patches image URLs onto rows
   stored before the collector extracted them. It heals only what the feed still lists;
   that limit is printed, not hidden. First run: 507 stored rows patched, 513/1183 live
   items carry a photo.
3. **`__MEDIA__` had no placeholder in `template.html`.** `render.py` was substituting a
   token that did not exist, so the substitution was a silent no-op.
4. **The briefing had no dashboard surface at all.** The +113 template lines from Step 2
   were the escalation scatter; nothing rendered a card. Added as a third grid column,
   with the certainty chip colour-coded and the vocabulary printed under the cards.

Snapshot schema 2 -> 3 (added `briefing`), following the precedent escalation set: a new
top-level key bumps the version. Four `consumer_notes` added saying what the block is —
a rendering of the blocks above, not a new measurement — and which field to gate on.

Also fixed: the SIGNALS panel was being crushed to a scrollbar. The escalation scatter
joined an aside whose four other panels were `flex:0 0 auto`, so the one flexing panel
absorbed the entire overflow. Given a `190px` floor, and the column itself now scrolls.

**Map label collision fixed 2026-09-04.** `reticles()` already had an avoidance loop, but it
compared *marker* positions against a fixed 190px guess while drawing labels up to 200px
wide — so the North America cluster printed four names through each other. It now tests the
box that actually gets painted, tries candidates right-then-left and up-then-down, seeds the
occupied set with the marker discs so a label can never cover another event's reticle, and
**drops the name rather than drawing it** when every candidate clashes: an unlabelled mark is
honest, a hidden mark is not. Also: `ctx.font = '10px var(--mono)'` never resolved — canvas
does not read CSS custom properties, so the assignment was ignored and `measureText` was
sizing a different face than the one being drawn.

**`brief` -> `dossier` rename 2026-09-04.** `brief.py` (markdown research artefact you ask
for and keep) and `narrative.py`'s `briefing` cards (live panel regenerated every minute)
were two different products a letter apart. The module, its two entry points
(`entity_dossier`, `situation_dossier`), the CLI command and the generated headings are now
`dossier`; the snapshot key stays `briefing`, since that is the published contract. Both
published names are kept as aliases — `worldmonitor brief` and `/api/brief` still work —
because renaming a command out from under someone's script is not worth the tidiness.

**`fetched_slices` prune bug fixed 2026-09-04.** `prune()` deleted slice markers with
`WHERE fetched < cutoff`, where `cutoff` is computed from event *time*. Every backfilled
marker carries today's `fetched` while describing a moment weeks back, so the marker
outlived the events it produced — the exact thing the docstring claimed it did not do.
Reachable break: `worldmonitor prune --days 7` clears events older than 7 days but clears
**no** markers, so the 7-to-30-day window has no events and a re-run of `backfill` skips it
as already fetched. A permanent hole inside retention.

`fetched_slices` gained a `slice_ts` column — the instant the slice covers, as distinct
from when it was downloaded — and prune now keys on `COALESCE(slice_ts, fetched)`.
`mark_slice(key, slice_ts)` takes it from the caller; `_heal_slice_ts` derives it from the
`gdelt:YYYYMMDDHHMMSS` key for markers written before the column existed. The heal runs on
every Store construction rather than once, because the 28-day backfill was mid-flight when
this shipped and held the old module: it kept writing NULLs until it exited, and a one-shot
migration would have missed every one of them. `prune()` heals before it deletes for the
same reason — a writer that predates the column can add NULLs after this process built its
Store, so trusting the startup heal alone would leave them keyed on `fetched`.

The fix errs in the safe direction. A marker dropped while its events survive costs one
re-fetch and inserts dedupe on uid; a marker kept after its events are gone costs a window
that can never be refilled.

Measured on the live database mid-backfill (507 markers, all downloaded that day):

| `prune --days` | markers cleared, old | markers cleared, fixed |
|---|---|---|
| 1 | 0 | 419 |
| 2 | 0 | 323 |
| 3 | 0 | 227 |
| 5 | 0 | 35 |

Zero at every window under the old predicate, which is the bug stated as a number.

**Not fixed, and worth knowing:** the live collector never calls `mark_slice` at all —
`fetched_slices` is written only by `backfill.py`. So the ledger records what was
backfilled, not what was collected, and a backfill re-downloads slices the poller already
ingested. Harmless (inserts dedupe on uid) but wasteful, and it means the table cannot be
read as "slices we have". The escalation model does not use it — it counts
`COUNT(DISTINCT ts)` per bucket from `events` — so nothing downstream is wrong today.

**Live collector marks slices 2026-09-04.** `fetched_slices` was written only by
`backfill.py`, so the ledger recorded what was backfilled rather than what was collected and
a backfill re-downloaded every slice the poller already had.

Collectors returned `list[Event]` with no channel for anything else. Rather than
special-casing gdelt in `Daemon.sweep`, `collectors/base.py` gained an additive `Batch`
(`events` plus `slices`, a tuple of `(marker key, slice instant)`) and `as_batch()` to
normalize either shape. Eight collectors still return a plain list and always will; only
gdelt returns a `Batch`. `Collector` is now `Callable[[], list[Event] | Batch]`, and both
call sites — `Daemon.sweep` and `_cmd_media`, which reads the rss collector directly — go
through `as_batch`, so nothing breaks the day another collector converts.

**The marking is done by the daemon, not the collector, and the ordering is the reason.**
A marker written inside `collect()` would land before the insert, so a marker could outlive
events that never arrived and a later backfill would skip the window as already fetched —
the failure the retention fix was about. It is also written *after* `record_collector`: a
bookkeeping failure must not make a collection that actually landed look like a failure.
Missing a marker costs one re-fetch, and inserts dedupe on uid.

Verified: one `Daemon.sweep(force=True)` on a throwaway database wrote exactly one marker,
for gdelt only, with `slice_ts` populated and 379 events committed; a `mark_slice` raising
is logged, keeps the events, leaves `last_ok` set and `last_error` NULL. On the live
database the first tick after restart wrote `gdelt:20260905013000`, `have_slice` now returns
True for it, and 0 markers had NULL `slice_ts`.

Two facts worth knowing, neither a bug:

- **GDELT's export stamps lead wall clock.** At 01:20:16Z `lastupdate.txt` pointed at
  `20260905013000`, so a live marker's `slice_ts` can read ~10 minutes into the future.
  Both paths use the same `:00/:15/:30/:45` grid, so keys match and resumability holds.
  Separately, `slice_stamps()` floors to the quarter hour and then steps back one, so a
  backfill never requests the two newest slices — a 30-minute lag that is irrelevant over
  672 hours.
- The gdelt interval is 900s, matching the slice cadence, so a stamp is normally marked
  once. A shorter interval would re-mark the same stamp and bump `fetched`; harmless
  precisely because prune now keys on `COALESCE(slice_ts, fetched)` and `slice_ts` is
  present. Before that fix it was another route to a marker outliving its events.
