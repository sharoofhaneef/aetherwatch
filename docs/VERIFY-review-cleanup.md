# A0 — the amplified correction-review markers, rehearsed

`PLAN-ABSORPTION.md` A0 asks for a migration that removes the review records the
old `correction_reviews` walk amplified, "scoped to that window", deleting the
dependency edges with the records and **reporting counts before and after rather
than deleting silently**. This records how that was built, what the counts are,
and the one place the plan's own instruction turned out to be wrong.

**Status: rehearsed against a byte-for-byte copy, not yet applied to
`data/events.db`.** The live database is unchanged pending the owner's approval.

## The plan's date scoping is wrong; use targeting instead

A0 says to scope the migration to the window `2026-09-12 11:51 → 2026-09-13
16:59`. The measured span is `12:51:18 → 17:59:28`, and more importantly the
window is the wrong instrument. The plan's implied reasoning was that the first
day's 39 markers were the honest pre-bug count and the next day's 76,147 were the
amplification. Measured, that is not what happened:

| day | markers | of which target another marker |
|---|---|---|
| 2026-09-12 | 39 | **33** |
| 2026-09-13 | 76,147 | 76,123 |

The compounding had already begun inside the first pass. Only **6** of day one's
39 markers are genuine, so a date cut would have kept 33 defective rows and called
the job done.

The property that actually separates them is structural. `dd9292a` fixed the walk
by excluding `kind='review'` from the recursive closure entirely — markers are
about other records, never subjects. So **a marker whose `document.target` is
itself a `review` record is one the fixed code can never produce again**, and that
is the deletion criterion:

```sql
SELECT r.id FROM ws_records r
 WHERE r.kind='review'
   AND EXISTS (SELECT 1 FROM ws_records t
                WHERE t.id=json_extract(r.document,'$.target') AND t.kind='review')
```

`EXISTS` rather than `NOT IN`: `json_extract` yields `NULL` for a malformed
document, and `NOT IN` over a set containing `NULL` is never true — it would have
silently protected exactly the rows most likely to be broken.

Every deleted row is inside the plan's window, so the migration is a strict subset
of what A0 authorised. It is narrower, not wider.

## What survives, and why it is not a rounding error

30 markers remain: **16 target a `delivery` record** and **14 target an
`intel_assessments` row** reached through the hoisted `cited` index. Both paths
are still live in the fixed code, so both are real work, not residue. They name 10
distinct cases and `workstation.records(store,'review')` still returns all 30 —
verified, because those markers are the highest-priority input to the daily
briefing packets at `workstation.py:468`, and deleting them would have quietly
emptied the top of the brief.

A0's exit criterion is "review records back to their pre-bug order of magnitude".
30 against the 39 the plan expected.

## The trigger, and why dropping it is the honest thing here

`ws_records` carries `ws_records_no_delete` — *"Workstation history is retained"*.
That rule is deliberate: analysts may not rewrite the record. This is the
documented exception to it, because these rows are not history, they are a
defect's output. The migration drops the trigger, deletes, and **recreates the
trigger inside the same transaction**, so there is no committed state in which the
database exists unguarded, and any failure rolls back both the rows and the guard.
Edges go first, records second, both under one `BEGIN IMMEDIATE`.

## The backup the plan did not have

A0 has no backup step against a 180 MB database. Added, and on by default —
`--no-backup` exists but says `backup SKIPPED at your request` in the output.

It uses SQLite's online backup API rather than copying the file. The existing
`data/backups/` set (`events.db.pre-workstation-20260912T013617`) was made by
copying `events.db`, `-wal` and `-shm` side by side. That is unsafe here: this
database is in WAL mode and a server normally holds it open, so the three files
can be captured at different instants. `Connection.backup` takes one consistent
snapshot of a live database into a single file needing no wal beside it. The
command refuses to start if free disk is under 1.2× the database size.

## The rehearsal

Run against a consistent copy at
`scratchpad/rehearsal/data/events.db`, not the live database.

```
migration 2: amplified correction-review markers
  markers span 2026-09-12 12:51:18 -> 2026-09-13 17:59:28
  before  records  76,218  (review  76,186  delivery  32  other   0)   edges  152,480
  to delete  records  76,156  edges  152,312   (target is itself a review marker)
  to keep    16 markers on a delivery, 14 on an assessment
  backup     ...\backups\events.db.pre-review-cleanup-20260913T212633 (180 MB, 0.9s)
  deleted    records  76,156  edges  152,312   in 13.9s
  after   records      62  (review      30  delivery  32  other   0)   edges      168
```

Checked on the result:

| check | result |
|---|---|
| `ws_records_no_delete` restored | yes — a `DELETE` on a delivery aborts with *"Workstation history is retained"* |
| `ws_records_immutable` intact | yes |
| `ws_migrations` | version 2 recorded |
| dependency edges naming a deleted record | **0** |
| the temp `doomed` table | dropped |
| re-running `--apply` | *"already applied; nothing to do"* — writes nothing |
| the 30 kept markers readable | yes, across 10 cases |
| **`maintenance` on the fixed code against the cleaned database** | **reviews 30 → 30, edges 168, in 0.9s** |

That last row is the one that matters. The same pass previously "took over thirty
minutes and exhausted memory" (`dd9292a`). It now converges to a no-op in under a
second, which is evidence both that the cleanup is complete and that the fix holds
against the cleaned corpus.

168 edges survive: 108 that never touched a marker, plus 2 apiece for the 30 kept
ones. 62 records survive: 32 deliveries plus those 30.

## How to run it

```
worldmonitor cleanup-reviews            # reports only; writes nothing
worldmonitor cleanup-reviews --apply    # backs up, deletes, reports after
```

Dry by default, and the counts print either way.

## One thing to settle before applying it to the live database

A uvicorn process (PID 37196, `.runtime/python312`) has been listening on 8788
since 17:59:59, which is **before `dd9292a` was committed at 20:18**. It is
running the pre-fix `correction_reviews`. `_warm_up` runs `maintenance` once at
startup, so this process has already had its pass — no marker has been written
since 17:59:28 — but any restart of it on that code would amplify again, and it
would do so against a freshly cleaned database.

**Restart it on the current tree before or immediately after applying the
migration.** It was not started by this session and has not been touched.
