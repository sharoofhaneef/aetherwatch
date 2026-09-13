# Stage D — real geography, verified

The plot layer now carries identity, so a position opens the record behind it,
and the surface states what it is and is not showing. Two claims the UI was
making turned out to be false; both are corrected here rather than left standing.

## The identity gap, resolved

`map_points` carried `{lat, lon, severity, category}` and nothing else, so a
plotted point could not open its evidence. It now carries `uid`.

**`uid` and nothing more.** Measured before choosing: `map_points` was already
the largest block in the document at **37.8 KB of 104 KB**, re-fetched every 60
seconds. Inlining each record's title and url would have roughly tripled it, to
carry evidence for the one point somebody eventually clicks. The uid costs
~28 bytes a point (+0.9 KB for the current 373), and the record is fetched from
`GET /api/event/{uid}` when a point is actually opened.

| Change | Where |
|---|---|
| `uid` on every plotted point | `worldmonitor/snapshot.py` |
| `store.event(uid, known_at=)` | `worldmonitor/store.py` |
| `GET /api/event/{uid}` | `worldmonitor/api.py` |
| `SNAPSHOT_SCHEMA_VERSION` 5 → 6 | `worldmonitor/__init__.py` |
| Selection, evidence panel, coverage line | `worldmonitor/web/command/{app.js,index.html,style.css}` |
| 14 tests | `tests/test_geography.py` (new) |

The uid is validated as `^[0-9a-f]{16}$` before it reaches the store, on the same
reasoning as the media cache key: it arrives from a document, and a document is
not a trusted source of identifiers. The route accepts `at`, so a point opened
from a replayed snapshot resolves against what the installation had collected by
that instant — an as-of point opening a row collected later would be lookahead
in a smaller costume.

## Two false claims in the panel that exists to be precise

**1. The surface said a point could not be opened.** The `LOCATION PRECISION`
note read *"A plotted point is a position and not a link to its evidence:
`snapshot.map_points` carries no record identity."* True when written; the whole
point of this stage was to make it false. Rewritten.

**2. The surface listed ISS as a plotted source.** It never was. Every ISS row
is category `orbital`, and `snapshot.build` excludes `orbital` from the plot
layer — correctly, because the ISS position is a spacecraft's sub-satellite
point, not a place where something happened. **Verified: 6 ISS rows in the
corpus, all `orbital`, 0 plotted.** The note now names the four sources that are
actually drawn (USGS, GDACS, EONET, GDELT) and says what happens to the ISS
track instead.

## What the map may claim it is showing

The plot layer takes the most severe coordinate-bearing rows of a **6-hour**
window, capped at **500**. Both were literals inside the builder, so a caption
stating them would drift silently. They are now `MAP_WINDOW_H` / `MAP_CAP` and
travel in a new `map_coverage` block:

```json
"map_coverage": {"window_hours": 6, "cap": 500, "plotted": 373, "eligible": 373}
```

The surface reads that rather than asserting a window of its own, and says so
when the snapshot does not carry it. When `eligible` exceeds `cap` it states what
the cap withheld — a map showing 500 rows of a busy window while its caption
implies it holds them all is a quiet overstatement.

## RSS stays regional

Unchanged in behaviour and now load-bearing in tests. The guard is
`lat is not None` in `snapshot.build`; the reason it is sufficient is that no RSS
row in the corpus carries a coordinate at all.

```
source            rows  with coords
gdelt            67068        63222   plotted
usgs              1854         1854   plotted
gdacs             1101         1101   plotted
eonet               99           99   plotted
iss                  5            5   orbital, deliberately not plotted
rss               3048            0   counted regionally, never plotted
polymarket/swpc/uk_flood/markets      0   never plotted
```

## Verification

Plan Verification 5 — *no RSS record is plotted as a point; every plotted point
traces to a row with non-null lat/lon* — checked against the live corpus by
resolving all 373 plotted uids back to their rows:

```
plotted points                : 373
resolve to a real row         : 373 (missing 0)
RSS records plotted           : 0
plotted rows with NULL lat/lon: 0
coords differing from the row : 0
by source: {'gdelt': 347, 'gdacs': 17, 'usgs': 9}
```

```
tests/test_{digest,intelligence,replay,research_api,workstation,geography}.py   6/6 PASS
grep -rE "#[0-9a-fA-F]{3,6}" worldmonitor/web/command/                          no matches
```

In Chrome, against live services:

| Path | Result |
|---|---|
| Click a point | Record opens: report (linked), source, category, region, country, reported position, severity, event time |
| Click the ocean | Selection dropped, highlight cleared |
| Drag across a point | No selection — only a press under 6px of travel counts |
| `n` / `p` | Steps through plotted points, easing each into view |
| `Escape` | Clears the selection |
| A uid the corpus no longer holds | *"plotted from the current snapshot, but its record is no longer held in the corpus"* — not presented as a broken link |
| Specimen `EMPTY` | 0 points, selection dropped, coverage reads unavailable; nothing invented |
| Console | Clean on a full load |

## One robustness bug found and fixed

A stale cached `index.html` meeting the new `app.js` threw
`TypeError: Cannot read properties of null` inside `clearSelection()` — and
because `renderSnapshot()` calls it on the no-data path, **one missing element
aborted the entire render**, taking every other panel down with it. Guarded:
a missing panel now costs that panel only. Verified by removing
`#point-evidence` from a live page and re-rendering — no throw, posture and all
373 points still drawn.

## Outstanding

- **The prototype still plots 10 hardcoded region centres**
  (`worldmonitor/web/prototype/app.js:6`, `const centers={N_AMERICA:[-100,40],…}`).
  That is a coarse inferred location drawn as an exact site, which
  `docs/PLAN-interface.md:31` forbids — but the prototype is Stage F's subject
  and Stage B was deliberately additive so as not to touch it. Flagged, not
  fixed, so the decision stays where the plan put it.
- **Keyboard stepping is `n`/`p`, not tab.** 500 focusable points would wreck the
  tab order; the globe stays one tab stop, the keys are in its `aria-label`, and
  the evidence panel is a live region so each selection is announced. Not tested
  with a screen reader.
- The corpus was refreshed during this work (collectors had not run for ~26
  hours), so the numbers above are from a live sweep on 2026-09-13.
