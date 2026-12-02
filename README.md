# AETHERWATCH — world monitor

A local, key-free global signal monitor. It collects world events from public
feeds, keeps its own history, derives baselines and short-horizon forecasts,
and publishes an atomic JSON snapshot that the sentinel layer reads.

Three rules the code holds to:

1. **No fabricated numbers.** Where history is too thin to support a statistic,
   the field says `insufficient_history` instead of carrying a made-up value.
2. **Deviation before volume.** GDELT is English-language-media weighted; a
   region's score is built from deviation against its *own* baseline, damped by
   its share of global coverage, so dense reporting is not read as instability.
3. **Theatrics stay in the display layer.** `tui.py` is the only module allowed
   to be dramatic. Everything it shows came from the analyzer.

## Install

```bash
cd ~/worldmonitor
python3 -m venv .venv
.venv/bin/pip install -e .
```

`--system-site-packages` is no longer needed and is worth *not* using: it was
hiding three undeclared dependencies that only failed on a clean venv —
`requests` (now ported to `httpx`, which the rest of the codebase already used),
`Pillow`, and `fastapi`/`uvicorn`. All are declared in `pyproject.toml` now.

## Set up on another device

```bash
git clone https://github.com/sharoofhaneef/world-monitor.git
cd world-monitor
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e .
.venv/bin/worldmonitor backfill --hours 48
```

The repository is private, so the clone needs GitHub credentials on that machine —
`gh auth login` followed by `gh auth setup-git`, or an SSH key.

Nothing else has to travel with it. There are no API keys and no config file; the only
machine-local state is `data/`, which is gitignored and entirely regenerable. `backfill`
rebuilds the 48-hour baseline from GDELT's static 15-minute slices and the USGS 30-day
feed, so a new checkout is one download from a working forecast rather than two days of
waiting. Set `WORLDMONITOR_DATA` only if the store belongs somewhere other than the
checkout.

The two machines do not share a store. Each accumulates its own history, so their scores
will disagree until both have a comparable window behind them — that is the honest
outcome, not a sync bug.

## Use

```bash
worldmonitor backfill --hours 48   # bootstrap history from static archives
worldmonitor once                  # one sweep of every collector + snapshot
worldmonitor dash --standalone     # live dashboard, polling in-process
worldmonitor run                   # headless poll loop
worldmonitor snapshot              # human summary of the published snapshot
worldmonitor snapshot --full       # raw JSON (the sentinel contract)
worldmonitor digest                # that contract reduced for an agent-sized reader
worldmonitor stats                 # store and collector health
worldmonitor web --open            # bake + open the HTML dashboard
worldmonitor escalate              # escalation axis: what kind of events, not how many
worldmonitor replay --at <iso>     # the report as of a past instant, or why it can't be
worldmonitor migrate               # promote CAMEO fields out of raw into columns
worldmonitor media --backfill      # fill the briefing's thumbnail cache
```

`migrate` and `media --backfill` are repair paths, not part of the normal loop: the poller
populates both going forward. Run `migrate` once after upgrading a database that predates
the CAMEO columns, and `media --backfill` to give rows stored before the RSS collector
extracted thumbnails a photo — it can only reach items the feed still lists, so it heals
recent history and nothing older.

## Three front ends

`worldmonitor dash` is the terminal UI. `worldmonitor web` bakes
`data/dashboard.html` — a single self-contained page
(canvas world map, glow markers scaled by severity, reticles on the worst five
events of the hour, posture arc, crawling feed). No server: the page inlines its
own data and coastlines, works from `file://`, and the poller re-bakes it every
cycle while the page reloads itself each minute. A served dashboard would have
meant a second process, a port and another unit to babysit.

`worldmonitor serve --collect` runs the daily intelligence application on
`127.0.0.1:8788`, with public-feed collection in the same process. Use `serve`
without `--collect` when a separate `worldmonitor run` daemon is already running.
The home page explains possible UK daily-life consequences, shows measured
consumer-price and fuel-price context, and links each assessment to a story timeline.

The connected geographic explorer remains at `/preview/`; the original research
console is at `/research`. Both query the real local store. All application assets
are packaged locally, and the static dashboard remains a separate export.

Research API windows must be positive and at most 90 days (2160 hours).
Search limits are 1–500, series buckets are 0.25–24 hours, and lead/lag
requests accept 0–168 lag buckets. Invalid bounds return HTTP 422; malformed
or non-finite replay timestamps return HTTP 400.

The honesty rules apply to every surface: `weak` anomalies render dimmed,
forecasts show their `skill_vs_naive` verdict, `insufficient_history` shows as
"no forecast" rather than being quietly dropped, and the prior-blend disclosure
sits in the footer.

## Research layer

```bash
worldmonitor search "undersea cable" --days 7 --urls
worldmonitor entity IRAN --days 7
worldmonitor compare RUSSIA UKRAINE
worldmonitor framing ISRAEL --axis outlet_kind
worldmonitor spikes --hours 24
worldmonitor leadlag --a entity=IRAN --b category=conflict,region=MIDDLE_EAST
worldmonitor dossier --entity SUDAN --days 7 -o sudan.md   # `brief` still works
worldmonitor serve                      # console at http://127.0.0.1:8788
```

**Sources.** 37 newswire outlets (`sources.py`) alongside the structured feeds,
each tagged with country of publication and funding type — `state`, `public`,
`commercial`, `specialist`, `ngo`. That metadata is the point: "TASS and the
Guardian both report X" is a different claim from "two British papers report X".
The labels are coarse and editable; `state` means state-owned or state-funded,
not a judgement about accuracy.

**Search** is SQLite FTS5 over event titles, with an `event_entities` index
mapping events to countries, actors and outlets. Countries are matched from a
lexicon of names, demonyms and capitals, longest-surface-first, so "South Sudan"
does not also register SUDAN.

**What the primitives answer:**

| command | question |
|---|---|
| `search` | what has been reported, by whom, with links |
| `entity` | volume, timeline, tone, co-occurring countries, sourcing verdict |
| `compare` | two entities side by side plus their joint coverage |
| `framing` | which words each publisher group uses for the same subject (log-odds) |
| `spikes` | who is running above their own baseline, corpus-change corrected |
| `leadlag` | does one series lead another, at what lag, with what n |
| `dossier` | a written dossier with evidence links and a limits section (`brief` is kept as an alias) |

**Corroboration is first-class.** Every entity view reports how many distinct
publisher countries carried it, and grades the result `corroborated` /
`weakly corroborated` / `single-origin` / `structured-feed-only`. Independence
is counted by country of publication, which is a proxy — syndication means many
outlets often repeat one wire, and the caveat says so.

**Spike ratios are corpus-corrected.** Adding feeds or backfilling lifts every
entity at once; the raw ratio and the corpus-normalised excess are both
reported, so a day of feed expansion cannot masquerade as world events.

**Framing refuses to guess.** If fewer than two publisher groups clear the
minimum headline count, it returns `insufficient_coverage` and the group sizes
rather than a comparison built on three headlines.

`backfill` matters: a monitor with one hour of data cannot forecast. GDELT
publishes every past 15-minute slice as a static file and USGS publishes a
30-day quake feed, so a 48-hour baseline is one download away rather than two
days of waiting. Backfill is resumable — fetched slices are recorded.

## Collectors

| name | source | gives |
|---|---|---|
| `gdelt` | GDELT 2.0 15-min export CSV | geo-coded world events, CAMEO codes, Goldstein scale, media tone |
| `usgs` | USGS earthquake feed | seismic, incl. 30-day backfill |
| `eonet` | NASA EONET | wildfires, storms, volcanoes, ice |
| `gdacs` | GDACS RSS | disaster alerts scored by population exposure |
| `swpc` | NOAA SWPC | space weather alerts + planetary K index |
| `rss` | BBC / Al Jazeera / DW | newswire framing, lexically scored |
| `polymarket` | Polymarket gamma API | prediction-market odds — leading indicator |
| `markets` | CoinGecko | 24/7 risk-appetite proxy |
| `iss` | wheretheiss.at | orbital telemetry (display only, zero threat weight) |

None need an API key. The GDELT DOC query API rate-limits shared IPs (HTTP 429),
which is why the static export path is used instead. A collector that fails is
recorded against its own name and the sweep continues.

## How scoring works

Per `(region, category)` series on 15-minute buckets, over a 48-hour window,
anchored to the **last complete bucket** (the in-flight one would always read as
a lull):

- **deviation** — z-score of the last hour's rate against the trailing baseline.
- **presence** — sustained severity-weighted activity, damped by
  `1 / (1 + 3 × regional share of global volume)`.
- **event score** — `100 × (1 − exp(−(deviation + 0.5 × presence) / 1.5))`.
- **combined** — `0.40 × structural prior + 0.60 × event score`.

The priors live in `priors.py` and are the one place a human judgement is baked
into a number — a pure-deviation index reads a chronically violent region as
"nominal" because violence is its baseline. `posture.prior_weight` in the
snapshot is the disclosure that this blending happened.

Forecasts are EWMA(0.35) with a Poisson-ish 80% interval, widened by observed
overdispersion. **Confidence is measured, not asserted**: each series is
walk-forward backtested one step ahead over its last 24 buckets, and confidence
is normalized accuracy × history depth. The `backtest` block carries the raw
numbers including `skill_vs_naive`, which goes negative when EWMA does worse
than predicting the running mean — that is left visible on purpose. A series
with fewer than `min_buckets_for_forecast` populated buckets returns
`status: insufficient_history` and no number at all.

Anomalies carry `baseline_confidence`, which rates the baseline being deviated
from — it is deliberately *not* called confidence, because it says nothing
about prediction.

Anomalies are ±2σ deviations, ranked by `|z| × (0.25 + confidence)` and tagged
`weak: true` when the baseline is too thin to trust — one event against a
near-zero baseline is arithmetically a huge z-score and epistemically nothing.

## The sentinel contract

`data/snapshot.json`, written atomically (tmp +
`os.replace`), so a reader never sees a partial document. Read it, never write
it. Top-level keys:

```
schema_version, callsign, producer, generated_at, as_of, known_at
posture     { index, level, prior_weight, drivers[], learning_mode, caveat }
hotspots[]  { region, combined, band, event_score, prior, trend_24h, drivers[] }
anomalies[] { region, category, z, direction, confidence, weak, samples }
forecasts[] { region, category, expected, interval, confidence, status }
correlations[] { a, b, r, samples }
escalation  { as_of, method, regions[], coverage, notes[] }   schema >= 2
briefing    { cards[], certainty_vocabulary, generated_at }    schema >= 3
known_at    null on a live document, an instant on a replay      schema >= 4
replay      { ok, reasons[], warnings[], sources[], ... }  replays only, schema >= 4
regions{}, coverage{}, top_events_1h[], orbital
```

`escalation` is the second scoring axis — what kind of events, not how many. Its
`regions[].gdelt_attention_z` is GDELT-only volume and is not `posture.index`, and it
carries its own `as_of` because it is scored on hourly buckets while the rest of the
report uses 15-minute ones.

`briefing` is a rendering of the blocks above, not a new measurement: every sentence is a
template selected by the certainty fields those blocks already publish, and none of it is
model-generated. Gate on `cards[].certainty` — `OBSERVED` is an instrument or agency
report, `MEASURED` is a statistic with enough history behind it, `PROVISIONAL` means the
arithmetic ran but the denominator, baseline or collection is too thin to lean on.
`cards[].media_key` names a thumbnail in the local cache and is resolved to bytes only
when the dashboard is baked; the snapshot never carries image data.

`known_at` is the knowledge cutoff and is **not** `as_of`. `as_of` is the last
complete bucket the scoring anchored to; `known_at` says which rows were legible
when it ran — null means every stored row, an instant means only rows ingested by
then. A document with a non-null `known_at` is a replay and also carries `replay`.

New keys are additive and the version is bumped when one appears, so read
`schema_version` as a floor (`>=`), never for equality.

`posture.learning_mode` is true while baselines are still settling: scores are
served, but alerting on them is not yet advised.

### The digest

`data/snapshot.json` is ~40,000 tokens. A local 7B agent has a 4,096-token window, so the
contract is roughly fifty times too large for the consumer it was written for.
`data/digest.json` is that document reduced to a few hundred tokens, written atomically
beside it on the same tick, and `worldmonitor digest` prints it.

```
digest_schema_version, snapshot_schema_version, callsign, producer
generated_at_iso    when the reduction ran
as_of_iso           the reading's own age — compute staleness from this, never from above
posture     { index, level, learning_mode, baseline_maturity, caveat }
hotspots[]  { region, label, band, combined, trend_24h, trend_status }
notable[]   { kind, certainty, region, headline }
escalation[]{ region, label, escalation_z, quadrant, thin, status }
coverage    { events_total, history_span_hours, collectors_are_live }
warnings[]  everything that should stop a reader leaning on the above
text        the whole of it rendered for a prompt, capped at 1,800 characters
```

It is **derived and never authoritative** — every value in it was published by the
snapshot, and the snapshot remains the contract. Read `digest_schema_version` as a floor
(`>=`), the same as the snapshot's.

The reduction lives here rather than in the consumer on purpose. A consumer reducing the
tree itself has to re-derive the honesty rules, and gets them wrong quietly: a `weak` flag
dropped, a `PROVISIONAL` statistic quoted as a finding, `gdelt_attention_z` read as
posture. So a caveat travels with its number or the number does not travel —
`gdelt_attention_z` is not carried at all, a `trend_24h` whose `trend_status` is not `ok`
is nulled rather than quoted, and no single briefing card kind may fill `notable`.

**The digest reports the age of the reading, not of the file.** Nothing polls unless
`worldmonitor run` (or `once`, or `serve --collect`) is running, and there is no Windows
service to do it. Re-reducing a five-day-old snapshot produces a brand-new file describing
five-day-old data, so anything only true at collection time — `collectors_are_live` — is
withheld past two hours and `warnings[]` says how old the reading is.

## As-of replay

```bash
worldmonitor replay --at 2026-09-06T12:00:00Z --check   # can the corpus support it?
worldmonitor replay --at 2026-09-06T12:00:00Z           # the report as of then
worldmonitor web --at 2026-09-06T12:00:00Z              # bake a dashboard for it
curl '127.0.0.1:8788/api/snapshot?at=2026-09-06T12:00:00Z'
curl '127.0.0.1:8788/api/replay?at=2026-09-06T12:00:00Z'   # feasibility, never refuses
```

`analyze()` always took a `now`, so recomputing the past was nearly free — and
nearly always wrong, because it read the whole database while doing it. Every
event carries both the moment it happened (`ts`) and the moment it landed here
(`ingested`); only the second says what was knowable. **Replay filters on
`ingested`, never on `ts`**, and every read in the analysis path goes through one
helper so no call site can reinvent the filter against the wrong column.

Measured on a synthetic 72-hour store: recomputing a past instant without the
cutoff read 2,880 events where 2,387 were knowable. That 21% is lookahead bias,
and any skill number derived from it is fiction.

**The rule is necessary and not sufficient.** A correct as-of read of an
incomplete history still produces a confident-looking report, so a replay is
gated before it renders:

- **The backfill cluster.** `backfill` downloads weeks of GDELT in one afternoon,
  so thousands of rows spanning weeks share one `ingested` instant. Replay to a
  moment before it and GDELT correctly returns nothing — and the analyzer, which
  cannot tell silence from absence, reports a world that went quiet.
- **The retention edge.** `prune` deletes events past `retention_days`; a window
  reaching behind it is empty for the same non-reason.

`--check` reports per source how much of the baseline window had actually been
ingested by the instant, in hours and rows. Hours rather than rows is the
headline: rows arrive with lag even in normal operation, so an as-of row count
always trails, while *whole hours with nothing at all* is what separates a hole
from a lull. The window's dominant source rules the verdict — it drives the
posture index and is the only input to the escalation axis; a thin minor source
warns instead. `--force` renders anyway and the refusal stays attached to the
document, so a consumer that ignored it cannot also lose the reason.

Two things are deliberately not replayed, and say so in the output rather than
faking it: `coverage.collectors` is live collector health with no history behind
it, and briefing thumbnails resolve against today's media cache.

A replayed dashboard is baked as `dashboard-replay-<stamp>.html`, never
`dashboard.html` — the poller owns that filename and would overwrite it within
the minute — and the page carries a banner stating the cutoff, because a replay
is otherwise pixel-identical to the live board.

The research layer (`search`, `entity`, `spikes`, `framing`, `leadlag`) is **not**
yet as-of aware; that is the query layer, and it is the next piece.

## Storage

SQLite in WAL mode at `data/events.db` inside the project — concurrent reader
plus writer, which is exactly the shape here (poller writing, dashboard and
console reading). Retention defaults to 30 days, applied by the daemon every 6
hours.

`data/` is gitignored: it holds the event store, the snapshot and the baked
dashboard, all regenerable. A fresh checkout bootstraps with
`worldmonitor backfill --hours 48`. Override the location with
`WORLDMONITOR_DATA=/some/path`; installed outside a checkout it falls back to
`~/.local/share/worldmonitor`.

If the search index ever drifts from the events table (manual surgery, an
interrupted index run), `worldmonitor index --reconcile` repairs both
directions.

At the default GDELT filter (diplomacy/cooperation events need ≥5 mentions) the
store grows by roughly 50k events/day.

## Related

Prior art: `koala73/worldmonitor` (AGPL-3.0) covers the same domain at far
larger scale. Its methodology informed the prior-blend and observability
damping here; no code was taken from it.

## Licence

AGPL-3.0-only, see [LICENSE](LICENSE). Copyright (C) 2026 Sharoof Haneef.
