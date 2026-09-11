# Daily-life intelligence

## Run

From an installed checkout:

```powershell
.venv\Scripts\python.exe -m worldmonitor.cli serve --collect
```

Open `http://127.0.0.1:8788/`. Collection, analysis and the browser application run
locally. Only source collection needs internet access. No language model, paid data,
cloud account or API key is required by the included collectors. Stop with Ctrl+C.
If a separate `worldmonitor run` is already active, omit `--collect`.

`serve` indexes up to 5,000 retained news/hazard reports at startup. The daemon and
**Update analysis** continue this bounded, resumable indexing. The button does not
fetch feeds. `worldmonitor once` also publishes intelligence after a single sweep.

## Workspaces

- **Daily briefing:** UK CPI and weekly petrol/diesel context, possible effects,
  source freshness and evidence links. Other selectable countries show the local
  impact coverage gap. The optional county filter affects England flood alerts only.
- **Tracked events:** paginated stories, reports, corrections and arrival times;
  evidence exports; reversible merge/split operations; saved assessment history.
- **Patterns:** reporting-share anomalies, recurring story coverage and exploratory
  lead/lag associations. Statistical patterns require eight days of continuous local
  collection. Insufficient history is not a negative finding.
- **Watchlist:** persisted watches and local updates when wording, hazard status or
  linked indicators change. Stale, partial or unavailable dependencies suspend
  evaluation. Indicator outcomes do not prove a causal pathway.
- **Sources:** geography, cadence, attribution, last attempt, latest measurement,
  fresh/empty/partial/error/stale/disabled states. England flood coverage is not UK-wide.

The existing world explorer is at `/preview/`, and the research console is at
`/research`. Structured GDELT records remain available there; the story layer groups
news and hazards rather than turning every GDELT row into a separate story.

## Interpretation and history

Version 1 uses explicit lexical triggers and reviewed explanatory templates for
fuel/transport costs, food/goods deliveries, and physical hazards affecting travel
or services. Broad mechanisms are hypotheses, not evidence that a particular UK
household has been affected. Negated or hypothetical headlines are conservatively
withheld. Headline-only analysis misses implicit mechanisms and complex negation;
inspect evidence and contradictions before relying on a finding.

Grouping requires matching category, broad geography, country and substantial title
overlap; ambiguous candidates remain separate. Publisher counts and distinct wording
are not counts of independent confirmation. Manual edits preserve membership history.

The default briefing considers the 100 most recent stories by event time. The event
list paginates beyond that. Changed stories are assessed incrementally, including
stories outside the briefing window. Watches evaluate independently of this window.

Evidence records retain source references, attribution, fingerprints, event time and
arrival time. Agency excerpts are archived where permitted. Other headline versions
share the raw corpus retention horizon; pruning removes their retained text while
keeping references and saved derived assessments. Original research event rows are
not overwritten by intelligence corrections, preserving existing snapshot semantics.

The knowledge-cutoff view filters evidence arrivals, memberships, indicator revisions
and saved assessments. Indexing old records today does not pretend the intelligence
layer existed when they were first published. Historical text that has expired is
explicitly unavailable. This view is not a guarantee of complete historical coverage.
Current watches are labelled as current and are not replayed.

Source continuity uses successful collection receipts, including successful empty
responses. Reporting-share denominators are specific to each publisher and collector.
Selected correlations are exploratory and unadjusted for multiple comparisons;
no calibrated probability or predictive skill is published. Watch updates retain
subsequent observations for prospective evaluation, without asserting causal outcomes.

## API and storage

The versioned API is `/api/intel/v1`:

- `GET /briefing?location=GB&county=...&at=...`
- `GET /stories?limit=50&offset=0&at=...`
- `GET /stories/{id}?location=GB&at=...`
- `GET /patterns?at=...`, `GET /sources?at=...`, `GET /watches`
- `POST /watches` with `{ "story_id": "...", "location": "GB" }`
- `DELETE /watches/{id}` disables a watch, preserving update history.
- `POST /edits`: `merge` with `story_id,target_id`; `split` with
  `story_id,evidence_ids`; `undo` with `edit_id`. Conflicts return 409.
- `POST /refresh` indexes retained records and publishes assessments; no network collection.

Instants accept ISO 8601 or Unix seconds. Invalid bounds/locations return 422;
invalid instants return 400. Local writes reject cross-origin requests. Source and
evidence links open separately; provider text is escaped in the interface.

Tables prefixed `intel_` and `collection_runs` are created additively in the existing
SQLite database. Existing CLI commands, research endpoints and `snapshot.json` are
preserved. Stop the process and back up `data/events.db` with SQLite's backup API
when transferring this installation; saved stories and watches are personal state,
not reconstructible from public feeds alone.

## Verification

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Regression coverage includes duplicates, corrections, time cutoffs, reversible edits,
source failure versus empty collection, geographic scope, indicator revisions,
retention, watch deduplication/suspension/outcomes and uniform corpus growth. Existing
research and replay checks run alongside these tests. Public collector availability
is separately checked live; an upstream timeout remains visible as degraded coverage.
