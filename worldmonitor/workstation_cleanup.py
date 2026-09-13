"""Migration 2 — remove the review markers the correction-review bug amplified.

`correction_reviews` used to walk `ws_dependencies` without excluding its own
output. Each marker it wrote became an edge the next pass walked, so a wire story
revised twice let the second correction's closure reach every marker the first
had created. `dd9292a` fixed the walk; it could not unwrite what had already been
written. This does that, once.

**The criterion is structural, not a date.** A marker is an artifact of the bug
exactly when its `document.target` is itself a `review` record, because the fixed
walk excludes `kind='review'` entirely and can therefore never produce one again.
Measured on the live corpus 2026-09-13: 76,156 of 76,186 markers target a review.
The 30 that remain target a `delivery` record (16) or an `intel_assessments` row
reached through the `cited` index (14) — both still producible by the fixed code,
so both are real work and stay.

Scoping by date would have been wrong. The plan that called for this assumed the
first day's 39 markers were the honest pre-bug count; they are not. 33 of those 39
already targeted other markers, so the compounding had begun within the first pass.
Only 6 of day one's markers are genuine. Targeting is the property that separates
them; arrival time only correlates with it.

`ws_records` carries a `ws_records_no_delete` trigger, because workstation history
is retained and analysts may not rewrite it. That rule is deliberate and this is
the documented exception to it: these rows are not history, they are a defect's
output. The trigger is dropped, the delete runs inside one transaction, and the
trigger is restored from `workstation_schema.SCHEMA` before the transaction
commits — so a failure anywhere leaves both the rows and the guard as they were.
"""

from __future__ import annotations

import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

VERSION = 2

# A marker whose target is another marker. `NOT EXISTS` rather than `NOT IN`
# because `json_extract` yields NULL for a malformed document, and `NOT IN` over
# a set containing NULL is never true - it would silently protect exactly the
# rows most likely to be broken.
DOOMED = """
SELECT r.id FROM ws_records r
 WHERE r.kind='review'
   AND EXISTS (SELECT 1 FROM ws_records t
                WHERE t.id=json_extract(r.document,'$.target') AND t.kind='review')
"""


def census(c: sqlite3.Connection) -> dict:
    """Every count the operator needs to judge the migration, before or after."""
    one = lambda sql, *a: c.execute(sql, a).fetchone()[0]
    doomed = one(f'SELECT count(*) FROM ({DOOMED})')
    spanning = c.execute(
        "SELECT min(created),max(created) FROM ws_records WHERE kind='review'").fetchone()
    return dict(
        records=one('SELECT count(*) FROM ws_records'),
        reviews=one("SELECT count(*) FROM ws_records WHERE kind='review'"),
        deliveries=one("SELECT count(*) FROM ws_records WHERE kind='delivery'"),
        other=one("SELECT count(*) FROM ws_records WHERE kind NOT IN ('review','delivery')"),
        edges=one('SELECT count(*) FROM ws_dependencies'),
        doomed_records=doomed,
        doomed_edges=one(f"""SELECT count(*) FROM ws_dependencies d
             WHERE d.parent IN ({DOOMED}) OR d.child IN ({DOOMED})"""),
        kept_reviews_on_delivery=one("""SELECT count(*) FROM ws_records r
             JOIN ws_records t ON t.id=json_extract(r.document,'$.target')
            WHERE r.kind='review' AND t.kind='delivery'"""),
        kept_reviews_on_assessment=one("""SELECT count(*) FROM ws_records r
            WHERE r.kind='review'
              AND NOT EXISTS (SELECT 1 FROM ws_records t
                               WHERE t.id=json_extract(r.document,'$.target'))"""),
        review_span=tuple(
            datetime.fromtimestamp(v).isoformat(' ', 'seconds') if v else None
            for v in spanning),
        applied=bool(c.execute('SELECT 1 FROM ws_migrations WHERE version=?',
                               (VERSION,)).fetchone()),
    )


def backup(db: Path, label: str = 'pre-review-cleanup') -> Path:
    """A consistent copy, taken through SQLite rather than by copying files.

    `data/backups/` already holds a `pre-workstation` set made by copying the db,
    wal and shm side by side. That is unsafe here: this database is in WAL mode
    and a server is normally holding it open, so the three files can be captured
    at different instants. The online backup API takes one consistent snapshot of
    a live database into a single file that needs no wal alongside it.
    """
    dest = db.parent / 'backups' / f'{db.name}.{label}-{time.strftime("%Y%m%dT%H%M%S")}'
    dest.parent.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(dest.parent).free
    need = db.stat().st_size
    if free < need * 1.2:
        raise RuntimeError(
            f'refusing to back up: {need/1e6:.0f} MB needed, {free/1e6:.0f} MB free')
    src = sqlite3.connect(db)
    try:
        out = sqlite3.connect(dest)
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()
    return dest


def apply(c: sqlite3.Connection) -> dict:
    """Delete the amplified markers and their edges. Caller owns the backup."""
    if c.execute('SELECT 1 FROM ws_migrations WHERE version=?', (VERSION,)).fetchone():
        return dict(skipped='already applied')
    c.execute('BEGIN IMMEDIATE')
    try:
        c.execute('CREATE TEMP TABLE doomed(id TEXT PRIMARY KEY)')
        c.execute(f'INSERT INTO doomed(id) {DOOMED}')
        edges = c.execute("""DELETE FROM ws_dependencies
             WHERE parent IN (SELECT id FROM doomed)
                OR child IN (SELECT id FROM doomed)""").rowcount
        c.execute('DROP TRIGGER ws_records_no_delete')
        records = c.execute('DELETE FROM ws_records WHERE id IN (SELECT id FROM doomed)').rowcount
        # Restored inside the same transaction: no window exists in which the
        # database is both committed and unguarded.
        c.execute("""CREATE TRIGGER ws_records_no_delete BEFORE DELETE ON ws_records BEGIN
 SELECT RAISE(ABORT,'Workstation history is retained');
END""")
        c.execute('INSERT INTO ws_migrations VALUES(?,?)', (VERSION, time.time()))
        c.execute('COMMIT')
    except Exception:
        c.execute('ROLLBACK')
        raise
    finally:
        c.execute('DROP TABLE IF EXISTS doomed')
    return dict(records=records, edges=edges)
