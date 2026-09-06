# AETHERWATCH — platform plan

Written 2026-09-04, superseding the scope (not the content) of `PLAN-features.md`.

`PLAN-features.md` planned a **monitor worth poking at by hand**. This plans the thing the
monitor is supposed to become: a real-time world-intelligence **platform** — a corpus you
query, features you compose, models you fit and score across finance, tech, markets,
geopolitics, military and calamities, and a knowledge base a sentinel AI can read.

The research-phase steps are not cancelled. Three of them turn out to be the platform's
spine rather than features on a list, and one gap that is not on that list blocks two whole
domains. That reordering is what this document is for.

---

## Ground truth: what the corpus covers today

Counted on `data/events.db`, 2026-09-04, with the 28-day GDELT backfill still running.

| domain the user named | source | rows | span | verdict |
|---|---|---|---|---|
| **geopolitics** | gdelt | 597,780 | 11.8d → 28d | real, with the media-density caveat |
| **calamities** | usgs / gdacs / eonet | 3,250 | 30d | real ground truth, coarse and regional only |
| — | rss | 1,189 | 29.5d | the only prose in the corpus |
| **market** | polymarket | 99 (37 questions) | 0.2d | a stub |
| **financial** | markets (CoinGecko) | 10 | 0.2d | nothing |
| **tech** | — | 0 | — | no source exists |
| **military** | — | 0 | — | gdelt quad-4 proxy only |

**Two of six domains have data.** The first line of `PLAN-features.md` is "scoped by what
the data can actually support today, not by what sounds good", and it applies harder here
than it did there. A framework designed against four imagined domains will be wrong in four
places, and the wrongness will not show up until each one is filled — at which point the
abstractions have already hardened. Build the spine against geopolitics and calamities,
where there is signal to be wrong about, and treat the other four as extensions the spine
must not assume the shape of.

Carried forward and non-negotiable: **GDELT is a media-density feed.** Any model built on
it models coverage, not events. That caveat has to survive every layer below.

---

## The gap that is not on the feature list: events vs observations

`events` is the only table, and it is **event-shaped**: a discrete occurrence with a
dedupe `uid`, a `severity`, a `lat`/`lon`, a `region`, and 30-day retention.

Prices and probabilities are not that shape. Verified in the live database:

```
ETHEREUM $2,454 (-1.91% 24h)   severity 0.191   lat None  lon None  region GLOBAL
BITCOIN  $79,618 (-1.67% 24h)  severity 0.167   lat None  lon None  region GLOBAL
```

`severity` here is `abs(24h_change)/10` — a price move coerced into a danger score.
`lat`/`lon` are NULL because a price has no location. And `collectors/markets.py` sets
`uid=stable_uid("markets", asset, hour)`, so the uid buckets to the hour: **re-polling
within the hour is deduped away.** The same is true of polymarket, which is holding
20 rows/hour across 37 distinct questions.

That is a downsample, and it is a defensible choice for a monitor. It is fatal for a
platform, because:

- **the time dimension is the data.** A price or an implied probability is meaningless as a
  single row; the series is the observation. Event dedupe semantics actively destroy it.
- **retention is wrong.** Events age out at 30 days because a 40-day-old wire story is not
  news. A 40-day-old price is exactly as informative as it was on the day.
- **`severity` is a category error** on an observation, and anything that reads `severity`
  across sources — the posture index, the map, the feed — is silently mixing a danger score
  with a normalized price delta.

**A second storage shape is required**: `observations(series_id, ts, value, …)` — regular
grid, no dedupe semantics, no severity, its own retention, and a `series` registry carrying
unit, source, and revision policy. This single gap blocks the financial and market domains
entirely and blocks every indicator-shaped signal in the others (rates, indices, counts,
implied probabilities, sentiment aggregates).

It is the highest-value thing to build, and nothing about the framework's data-access layer
can be designed honestly until it is decided, because the layer has to serve both shapes.

---

## The ordering constraint: lookahead

`PLAN-features.md` Step 6 (as-of replay) is listed as "independent, do whenever". That was
right for a monitor and is wrong for a platform.

Every prediction, probability and backtest the platform emits is only worth the instant it
is computed as-of. Step 6's own note is the reason: **filter on `ingested`, not `ts`** —
filtering on event time hands a model rows that had not arrived yet. Without a lookahead-free
as-of recomputation, every model score is contaminated and every "skill" number is fiction.

So Step 6 is not one item among eight. It is the precondition for the entire predictive
surface. It also has a consequence the plan already states and the platform must inherit:
backfilled GDELT rows share one `ingested` cluster, so replay to an instant before that
cluster is structurally impossible for GDELT — **refuse it and say why** rather than
rendering a fake lull.

---

## The framework

What "a framework to interact with the world monitor separately" has to be, in layers.
Each one has a single rule attached that the layer exists to enforce.

**1 — Corpus access.** Both shapes (`events`, `observations`) behind one client, with
as-of built in rather than bolted on: every read takes an optional instant and means
`ingested <= at`. This is `PLAN-features.md` Step 7 (structured search) generalized from a
search box into a query layer.
*Rule: no read returns a bare number. Every result carries its substrate (which source,
which corpus size), its sample count, and its `weak`/`status` flags. If a downstream model
can obtain a value without its caveat, the caveat is gone.*

**2 — Features.** Named, versioned, addressable derived series — `material_share(region)`,
`gdelt_attention_z(region)`, `amplification(region)`, hazard indices. These already exist and
are **buried inside `analyzer.py` and `escalation.py` as function internals**. A platform
needs them computable standalone, as-of any instant, and reproducible from a spec.
*Rule: a feature must declare what it is normalized against. The 3→37 RSS incident made
every country on earth spike 10-17x until spike ratios were divided by corpus-wide rate
change; a feature that does not name its denominator will repeat it.*

**3 — Models.** User-defined, consuming features, emitting predictions with intervals.
`PLAN-features.md` Step 8 (watchboard / saved queries) is this in embryo.
*Rule: scored by walk-forward one-step-ahead backtest, never by fit, and `skill_vs_naive`
stays visible when negative. The existing forecast layer already does this after the scar
where every mature series scored 0.94 confidence regardless of predictive power. Never
report window length or sample count as confidence.*

**4 — Domains.** Finance, tech, market, geopolitics, military, calamities as first-class
namespaces, each declaring its sources and its coverage honestly — including "none".
*Rule: an empty domain reports as empty. It does not fall back to a geopolitical proxy and
call itself military coverage.*

**5 — Knowledge base.** Distinct from `snapshot.json`, which is a point-in-time state
document and should stay one. A knowledge base is accumulated and queryable: what changed,
what was predicted, what actually happened, what the model got wrong.
*Rule: it stores outcomes against predictions. A knowledge base that only stores what was
believed, never what was true, teaches a sentinel to be confident.*

---

## Filling the four empty domains

Every source below is a **candidate to verify, not a fact**. The scars are specific:
ReliefWeb returns 403 without an approved appname, `api.gpsjam.org` does not resolve, and
the GDELT DOC API returns 429 on this IP while its static export path works fine. So:
**verify live, and assert on parsed record count, not on HTTP 200.** Prefer key-free, per
the project's existing constraint.

- **financial** — needs the observations table first. Candidates: Stooq CSV, ECB SDW,
  US Treasury fiscal data. Rates, FX and indices matter more than crypto here; CoinGecko is
  a risk-appetite proxy and was never meant to carry the domain.
- **tech** — Hacker News Firebase, GitHub public events, arXiv, NVD/CISA KEV for
  vulnerability flow. CVE and advisory feeds are the most signal-dense and the most
  event-shaped, so they fit the existing schema unchanged.
- **military** — the hardest and the easiest to fool yourself about. UCDP is open;
  ACLED needs registration. Aircraft/vessel tracking is a different order of complexity and
  mostly key-gated. Until something lands, the honest report is that GDELT quad-4 is a
  media-coverage proxy for material conflict and **not** military coverage.
- **market** — polymarket is already collected but only ~20 questions per poll survive the
  keyword screen, and its probabilities are being stored as events. Manifold and Metaculus
  are additional key-free candidates. This domain is closest to real: it needs the
  observations table far more than it needs new sources.

---

## Sequencing

```
observations table ──┬── financial domain
                     ├── market domain (polymarket probabilities as series)
                     └── indicator features everywhere else
as-of / replay ──────── every model, backtest and probability the platform emits
   │
   └── query layer (Step 7) ── feature registry (Step 2 above) ── models ── knowledge base

28-day GDELT backfill ── unbiased-denominator baselines  [RUNNING, on the critical path]
dyad graph (Step 3), amplification (Step 4), neglect (Step 5) ── first real features
```

The backfill is not a side task. Twenty-eight days of unbiased-denominator GDELT is what
makes hour-of-day baselining possible and what every geopolitical feature will be scored
against; until it lands, the baselines are two days of a flat window.

Suggested first cut: **observations table → as-of replay → query layer**, then port the
three existing analyzer signals into the feature registry as the first real test of whether
the abstraction holds.

---

## Standing rules

Carried from `feedback-worldmonitor` and `PLAN-features.md`, and they get stricter here,
because a platform hands its numbers to something that will not check them:

- Never report window length or sample count as confidence.
- Anchor to the last complete bucket; the in-flight one always reads as a lull.
- Normalize every rate metric by corpus-composition change.
- Tag tiny-denominator findings `weak` rather than surfacing them as findings.
- An empty domain reports empty; it never borrows another domain's proxy.
- Provenance travels with the number, through every layer, to the consumer.


---

## Build log

**Observations table done 2026-09-04.** Two tables, both new, neither replacing `events`.

`series` is the registry — `series_id`, `source`, `domain`, `unit`, `label`, `first_seen`,
`last_seen`. No `revision` field: none of the sources in hand restate history, and the
append-on-change mechanism below handles a restatement correctly without a field declaring
the policy. Four dead-code scars landed in one day already; a column nothing reads would be
the fifth.

`observations` is `(series_id, ts, value, ingested)` with `PRIMARY KEY (series_id, ts,
ingested)` and an index on `ingested` alone, so "everything known as of T" across series is
cheap for the corpus-access layer later.

Three design decisions worth keeping:

- **`ingested` from the first row.** As-of replay is the next spine piece and it filters on
  `ingested <= at`, never on `ts`. Recording it later is impossible — the history would have
  no arrival times — so it goes in before anything else is built on the table.
- **The store stamps `ingested`, not the caller.** A collector must not be able to backdate
  its own arrival.
- **Append on change, never overwrite.** A poller running faster than its source publishes
  would otherwise write an identical row every cycle, so a value is appended only when it
  differs from the newest one already recorded for that `(series, ts)`. A genuine
  restatement therefore *does* append, and the resulting pair of rows is exactly what lets
  an as-of read return what was known then rather than what is known now.

`Batch` gained `observations` and `series` — the additive return type built for slice
markers took this at no cost. `Daemon.sweep` registers the series before writing the values,
so a `series_id` in `observations` always has an entry describing what it means.

`polymarket` and `markets` now emit both shapes: observations as the real record, and their
existing Events kept so the feed, map, TUI and console filters keep rendering. The Event
copy is a display artefact and is commented as one.

**Verified with the failure that motivated the table.** Polling a stubbed collector three
times — same price, same price, moved price — leaves the event count deduped-flat at 1
while observations go 1 → 1 → 2. The move that the hourly-bucketed uid destroys is kept.
Reading the series as-of the first ingest returns 79,618; reading it now returns 79,999.
Live after restart: `markets` appended 4/4, `polymarket` 20/20, and `worldmonitor series`
reports 4 financial series and 20 market series while naming the four empty domains as
having no source rather than implying coverage.

Also verified across an hour boundary, which is a different code path — a new PK tuple
rather than the value-differs branch, and the one that makes this a series rather than a
one-row table. Four polls at three instants (one of them a restatement) give three distinct
points, a span that widens, and an unchanged event count of three. `since_ts` + `until_ts`
+ `as_of` passed together bind in the right order through the correlated subquery, which is
worth asserting given the scar about parameters binding in SQL text order.

Note `list_series()["points"]` counts observation **rows**, so a restatement makes it exceed
the number of distinct instants — the run above reports `points=4` for a three-point series.
That is the honest number for storage; it is not the series length, and nothing should read
it as one.

One bug found in the writing: `rowcount` lives on the sqlite3 **cursor**, not the
connection, so `c.rowcount` after `c.execute(...)` raises `AttributeError` — and because
`Daemon.sweep` wraps the whole collector body, it surfaced as a silent collector failure
with the events already inserted, not as a crash.

**Open question for the author, not changed here.** `_CATEGORY_WEIGHT["market"] = 0.15`
carries the comment *"severity is a probability, not a threat level, so it is weighted low"*.
That reasoning covers a Polymarket probability. It does not cover a CoinGecko price, whose
severity is `abs(24h_change)/10` — neither a probability nor a threat. A deliberate decision
was made there, so it stands until its author revisits it; the observations do not repeat
the coercion either way.

**As-of replay done 2026-09-06.** `ingested <= at` now reaches `events`, which was the
precondition for the entire predictive surface: `analyze()` has always taken a `now`, so
every historical recompute the monitor could already do was reading the whole database
while doing it.

One helper, `store._known`, produces the fragment and its argument, and every as-of read
goes through it. That is the point of it existing — the filter is one column away from
being wrong in a way nothing would report, and a call site that wrote its own `WHERE`
could pick `ts` and look fine. Nine read methods take `known_at`; `analyze`,
`analyze_escalation` and `snapshot.build` thread it down and publish it.

Named `known_at`, not `as_of`. The analyzer already publishes an `as_of` meaning the last
complete bucket it anchored to, and two concepts under one name in a document a sentinel
reads is how the confidence scar happened. `series_values(as_of=)` was renamed to match
(one caller); the `--as-of` flag on `worldmonitor series` is kept as an alias.

**The gate is the actual work.** Filtering correctly on `ingested` is a two-line change and
is not sufficient: a correct as-of read of an incomplete history still renders a confident
report. This plan already named the case — backfilled GDELT rows share one `ingested`
cluster — and the honest response is to refuse, not to render. `replay.feasibility` probes
per source over the baseline window and reports **hours covered**, not rows: rows arrive
with lag in normal operation so an as-of row count always trails, while whole hours holding
nothing is what distinguishes a collection hole from a quiet world. The window's dominant
source rules the verdict, since it drives the posture index and is the sole input to the
escalation axis; a thin minor source warns. `--force` renders past a refusal and the
refusal travels with the document.

Verified against fixtures with `ts` and `ingested` deliberately separated, because the live
database cannot test this — every row in it arrived in one backfill cluster, so it only
exercises the refusal path. Four scenarios, 21 assertions: live ingest replays cleanly and
withholds exactly the rows ingested after the cutoff; a backfill cluster is refused and,
forced, renders `posture 0.0` off zero events, which is the fake lull in the flesh; a thin
non-dominant source warns without refusing; future instants and pre-corpus windows are
caught. The measured bias on the healthy fixture: 2,880 events read without the cutoff
against 2,387 knowable, 21% of them lookahead.

The live store agreed. Replay to now reproduces the live posture exactly (37.1 ELEVATED);
replay to 12 hours back is refused naming the ingest instant; replay to 21:50, while the
backfill was still mid-flight, is refused at `structurally_thin` 40/49 hours — the gate
catches partial backfills, not only all-or-nothing ones.

Not replayed, and labelled rather than faked: `coverage.collectors` is live health with no
history, and briefing thumbnails resolve against today's cache. A replayed dashboard bakes
to `dashboard-replay-<stamp>.html` and carries a banner — the poller owns `dashboard.html`
and would overwrite a replay written there within the minute, and a replay is otherwise
pixel-identical to the live board.

Schema 3 -> 4: `known_at` (always present, null when live) and `replay` (replays only).

**Three undeclared dependencies found, all masked by one instruction.** The README said to
build the venv with `--system-site-packages`, so `media.py`'s `import requests` resolved
against the system Python and nobody noticed it was never declared. On a clean venv it is a
hard `ModuleNotFoundError` at module import, and `snapshot.build` imports `media`
unconditionally — so a fresh clone could not publish a snapshot at all, which is how this
was found: `backfill` completed 67,382 events and then exited 1 on the write.

`requests` is now `httpx`, which every collector already used, with `follow_redirects=True`
made explicit — it is not httpx's default and wire thumbnails routinely sit behind a CDN
redirect, so porting without it would have turned a crash into a silent no-op.

The other two were quieter and worse. `Pillow` is imported *inside* `media.fetch`'s
`try/except Exception`, which exists so a missing photo cannot take down a poll cycle — and
which therefore also swallows "Pillow is not installed" into a permanent, silent "no
thumbnails, ever". `fastapi`/`uvicorn` back `worldmonitor serve`, one of the three front
ends the README documents and one of the two systemd units. Both are declared now, and the
README no longer asks for `--system-site-packages`.

Also fixed: `worldmonitor web --open` shelled out to `xdg-open` unconditionally, so the flag
raised on Windows after baking correctly. It now dispatches per platform and treats failure
as non-fatal — a dashboard that bakes and then dies on the convenience flag is a worse
outcome than one that prints its path.

**Two fabricated-confidence bugs, found by looking at the replay in a browser 2026-09-06.**
Rendering a forced replay of an empty corpus put both on screen at once, which is the
argument for looking at a surface rather than asserting it works from the JSON.

1. **`posture.learning_mode` could never be true.** `buckets_observed` was `len(edges)` —
   the size of the bucket grid, fixed at 193 by the 48h/15min window arithmetic and
   identical whether the database holds 69,000 events or zero. So
   `maturity = buckets_observed / expected_buckets` was 1.0 on every installation from the
   first run, and `learning_mode` was permanently false. A completely empty store reported
   `baseline_maturity: 1.0, learning_mode: false` — the README promises that flag is "true
   while baselines are still settling", and it was structurally incapable of it. This is
   the standing rule (*never report window length as confidence*) violated in the one field
   whose entire job is to carry that warning to a sentinel. `analyze` now separates
   `buckets_in_window` (the grid) from `buckets_populated` (how many hold anything) and
   maturity keys on the second. Both are published. The live store is unaffected —
   193/193 populated, maturity 1.0, posture 37.5 either way — which is why nothing caught it.

   The corroborating detail: `template.html` has a `learnbadge` element that had never once
   been rendered. Unreachable UI was the symptom nobody read.

2. **The verdict card asserted MEASURED unconditionally.** Every other card in
   `narrative.py` computes `PROVISIONAL if provisional else MEASURED`; `_verdict_card` —
   the top-line, the one most likely to be read — hardcoded MEASURED. So the zero-event
   replay published "Global posture: NOMINAL (0.0)" tagged as a statistic with enough
   history behind it. It now downgrades on `learning_mode` and prints what fraction of the
   window has data behind it. The briefing's whole thesis is that a thin reading should be
   grammatically incapable of sounding confident; the card making the largest claim was the
   one exempt from it.

Both are pre-existing and neither is caused by replay. Replay is what made them visible: it
is the only way to put the analyzer in front of a corpus thin enough for the honesty fields
to matter, which is an argument for the feature beyond backtesting.

**Next:** the query layer — `research.py` (`search`, `entity`, `spikes`, `framing`,
`leadlag`) reads the corpus directly and is not as-of aware, so the replay guarantee stops
at the snapshot boundary today. That is stated in the README rather than left to be
discovered.
