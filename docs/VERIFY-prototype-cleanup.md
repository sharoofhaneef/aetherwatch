# Stage F — prototype cleanup, verified

The plan's last stage before `Knowledge` names two defects in the legacy
`/preview` surface: an orphaned matrix drill-down and three `:root` palettes
stacked in one stylesheet. Both are fixed. One extra leftover of the dead
palettes turned up while reading and is fixed with them.

## The orphaned drill-down

`renderMatrixSelection` rendered a header for a cell the table no longer drew.

`matrixCell` is set when the reader selects a count in the connection matrix.
`renderMatrix` rebuilds the table from the *current* `records`, but nothing
cleared the selection, so after any scope change the panel kept a header naming
a feed and region with **0 records** and a Clear button, sitting under a table
where that pair no longer appeared.

Reproduced in Chrome against the real index before the fix — `matrixCell` set to
`usgs/OCEANIA`, a pair with no cell drawn, then the old unguarded call:

```
cell still drawn : false
header rendered  : "USGS / Oceania - 0 records  Clear selection ×"
rows beneath it  : 0
```

The fix drops the selection when its cell is gone, in the two places the table
is rebuilt: after the links are computed, and on the empty-scope early return
that precedes them. A cell that is still drawn always has records behind it, so
the empty header cannot return by another route.

Verified on 100 live records across 27 matrix cells:

| Flow | Before | After |
|---|---|---|
| Select `rss/EUROPE`, then filter the rail to USGS | header for a cell not in the table | header cleared, `matrixCell` null |
| Search matching nothing (0 records) | selection survived the early return | cleared; nothing stale on the way back |
| Rebuild with the selected cell still present | kept | kept, `aria-pressed` still true |

The last row is the one that matters for not over-correcting: a selection is
dropped only when its cell is gone, never merely because the table redrew.

## Three palettes, one of them alive

`style.css` carried `:root` blocks at lines 1, 13 and 35 — a base teal, the
obsidian ivory/copper study, and the futuristic operations layer. All three set
the same custom properties on the same element, so **the last one won every
token document-wide**, regardless of where a `var()` was read. The first two
were painting nothing while still reading as three live palettes.

What was actually computing, and is now declared once at the top of the file:

- the operations palette, entire;
- `font-family` from the obsidian block — the only declaration of its `:root`
  that ever reached the page, which is exactly why that block's palette is dead
  while its structural rules are not;
- `color-scheme` and `font-synthesis` from the base block.

The obsidian layer's structure is untouched, as the plan requires: the
connection matrix, the evidence photo and its unavailable state, and that
layer's media queries.

**Measured equivalence.** Old and new served side by side and compared in
Chrome over 505 elements × 26 computed properties — colour, background, every
border, radius, font, spacing, grid, shadow, opacity, fill, stroke, size:

```
oldCount 505   newCount 505   diffCount 0
```

`:root` blocks 3 → 1; stylesheet rules 390 → 388. No pixel changes; the live
value is now findable in one place.

These are deliberately **not** the `shared/tokens.css` names. This is the legacy
prototype: `--cyan` holds a teal and `--amber` is decorative, both of which
`tokens.css` forbids. Renaming belongs to the `/command` shell that absorbs this
surface, where the change can be looked at rather than assumed.

## One leftover found while reading

`index.html` set `<meta name="theme-color" content="#070e15">` — the retired
base palette's `--bg`. The live ground is `#070914`, so the browser chrome was
tinted to a layer that had stopped painting. Corrected, and the `?v=obsidian-4`
asset version bumped to `?v=ops-5`, since "obsidian" now names a retired palette.

## Suite

All tests pass: `test_workstation` 58, `test_intelligence` 28, `test_geography`
14, `test_research_api` 6, plus `test_digest` and `test_replay`. No console
errors on the exercised surface.

Incidentally confirming the correction-review fix committed alongside this
stage: server start-up reports `warm-up maintenance finished in 2.5s`, the pass
that previously ran for over thirty minutes before exhausting memory.

## Outstanding

- Stage F is closed. Stages G–I (`Knowledge` on graphify, `Automation`,
  `Projects`) remain unstarted, and the graphify dev-tooling prerequisite is
  still unfulfilled.
- The prototype's 10 hardcoded region centres are **not** addressed here. They
  are the interface rules' problem with this surface, not Stage F's scope, and
  Stage D already gave `/command` true coordinates; this surface is scheduled
  for absorption rather than repair.
- Browser checks were Chrome only.
