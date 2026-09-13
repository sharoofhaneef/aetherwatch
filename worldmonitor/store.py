"""SQLite persistence. WAL mode so the poller can write while a UI reads."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from .cameo import CAMEO_COLUMNS, columns_from_raw
from .config import CONFIG, Config
from .model import Event, Observation, Series
from .intel_schema import SCHEMA as INTEL_SCHEMA

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    uid       TEXT PRIMARY KEY,
    ts        REAL NOT NULL,
    source    TEXT NOT NULL,
    category  TEXT NOT NULL,
    title     TEXT NOT NULL,
    severity  REAL NOT NULL,
    lat       REAL,
    lon       REAL,
    region    TEXT NOT NULL,
    country   TEXT,
    url       TEXT,
    raw       TEXT NOT NULL,
    ingested  REAL NOT NULL,
    -- CAMEO fields promoted out of `raw` so they can be indexed and aggregated.
    -- Only GDELT populates them; every other collector leaves them NULL.
    quad        INTEGER,
    root        TEXT,
    goldstein   REAL,
    tone        REAL,
    mentions    INTEGER,
    num_sources INTEGER,
    actor1      TEXT,
    actor2      TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts       ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_cat_ts   ON events(category, ts);
CREATE INDEX IF NOT EXISTS idx_events_reg_ts   ON events(region, ts);
CREATE INDEX IF NOT EXISTS idx_events_src_ts   ON events(source, ts);

CREATE TABLE IF NOT EXISTS collector_state (
    name        TEXT PRIMARY KEY,
    last_run    REAL,
    last_ok     REAL,
    last_error  TEXT,
    last_count  INTEGER DEFAULT 0,
    total_count INTEGER DEFAULT 0
);

-- Full-text index over titles. Standalone rather than external-content: the
-- duplication is a few MB and it avoids trigger-sync bugs on a live DB.
CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
    uid UNINDEXED, title, tokenize='porter unicode61'
);

-- Entities mentioned by each event, for entity-centric research queries.
CREATE TABLE IF NOT EXISTS event_entities (
    uid    TEXT NOT NULL,
    entity TEXT NOT NULL,
    kind   TEXT NOT NULL,
    PRIMARY KEY (uid, entity, kind)
);
CREATE INDEX IF NOT EXISTS idx_ent_entity ON event_entities(entity, kind);
CREATE INDEX IF NOT EXISTS idx_ent_uid    ON event_entities(uid);

CREATE TABLE IF NOT EXISTS index_state (key TEXT PRIMARY KEY, value TEXT);

-- Continuous measurements: prices, implied probabilities, rates, indices.
-- Deliberately NOT the events table. An event is a discrete occurrence with a
-- dedupe uid, a severity and a place; an observation is the value of a named
-- series at an instant, and the series is the data. Forcing one into the other
-- destroyed the time dimension: markets.py buckets its uid to the hour, so
-- re-polling inside an hour was deduped away, and `severity` on a price row was
-- abs(24h_change)/10 — a price move coerced into a danger score.
CREATE TABLE IF NOT EXISTS series (
    series_id  TEXT PRIMARY KEY,
    source     TEXT NOT NULL,
    domain     TEXT NOT NULL,   -- financial|market|tech|geopolitics|military|calamities
    unit       TEXT NOT NULL,   -- usd|probability|percent|count|index
    label      TEXT,
    first_seen REAL,
    last_seen  REAL
);

-- Append-on-change, never overwrite. `ts` is the instant the value describes,
-- `ingested` the instant we learned it — the pair is what makes a lookahead-free
-- as-of read possible, and it has to be recorded from the first row or the whole
-- history is unusable for backtesting. A publisher that restates a past value
-- simply appends a second row for the same ts; the reader takes the latest
-- `ingested <= at`, so replay sees what was actually known then.
CREATE TABLE IF NOT EXISTS observations (
    series_id TEXT NOT NULL,
    ts        REAL NOT NULL,
    value     REAL NOT NULL,
    ingested  REAL NOT NULL,
    PRIMARY KEY (series_id, ts, ingested)
);
-- The PK prefix serves single-series reads. This one serves "everything known
-- as of T" across series, which the corpus-access layer wants.
CREATE INDEX IF NOT EXISTS idx_obs_ingested ON observations(ingested);

-- Marks GDELT 15-minute slices already ingested, so backfill is resumable.
-- `fetched` is when we downloaded it; `slice_ts` is the instant the slice
-- covers. Retention needs the second one — see Store.prune.
CREATE TABLE IF NOT EXISTS fetched_slices (
    key      TEXT PRIMARY KEY,
    fetched  REAL NOT NULL,
    slice_ts REAL
);
"""

# Declared types for the CAMEO columns when they have to be added to a database
# that predates them. Kept beside CAMEO_COLUMNS so the two cannot disagree.
_CAMEO_COLUMN_TYPES = {
    "quad": "INTEGER",
    "root": "TEXT",
    "goldstein": "REAL",
    "tone": "REAL",
    "mentions": "INTEGER",
    "num_sources": "INTEGER",
    "actor1": "TEXT",
    "actor2": "TEXT",
    "actor1_code": "TEXT",
    "actor2_code": "TEXT",
}

# Indexes over the promoted columns. Deliberately NOT part of _SCHEMA: creating
# them before the 115k-row backfill means every UPDATE maintains two indexes for
# nothing. `worldmonitor migrate` creates them once the values are in place.
_CAMEO_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_events_quad   ON events(region, ts, quad);
CREATE INDEX IF NOT EXISTS idx_events_actor1 ON events(actor1, ts);
"""


def _migrate(c: sqlite3.Connection) -> list[str]:
    """Add columns a database created by an older version is missing.

    Idempotent, and safe to run on every Store construction: the daemon, the
    console and the CLI all open the same file, and whichever gets there first
    must not leave the others looking at a half-built table.
    """
    have = {r[1] for r in c.execute("PRAGMA table_info(events)")}
    added = []
    for name in CAMEO_COLUMNS:
        if name not in have:
            c.execute(f"ALTER TABLE events ADD COLUMN {name} "
                      f"{_CAMEO_COLUMN_TYPES[name]}")
            added.append(name)
    if "slice_ts" not in {r[1] for r in c.execute("PRAGMA table_info(fetched_slices)")}:
        c.execute("ALTER TABLE fetched_slices ADD COLUMN slice_ts REAL")
        added.append("fetched_slices.slice_ts")
    _heal_slice_ts(c)
    return added


def _heal_slice_ts(c: sqlite3.Connection) -> int:
    """Fill `slice_ts` on markers written before the column existed.

    A migration is the one place allowed to know a caller's key format: markers
    are written as `gdelt:YYYYMMDDHHMMSS`, and the stamp is the slice's own
    instant. Rows whose key does not parse keep a NULL and fall back to
    `fetched` in prune, which is the behaviour they already had.

    Runs on every Store construction and is a no-op once filled — the backfill
    that is mid-flight while this ships holds the old module and will keep
    writing NULLs until it exits, so a one-shot migration would miss them.
    """
    rows = c.execute(
        "SELECT key FROM fetched_slices WHERE slice_ts IS NULL"
    ).fetchall()
    pairs = []
    for (key,) in rows:
        stamp = key.rsplit(":", 1)[-1]
        try:
            dt = datetime.strptime(stamp, "%Y%m%d%H%M%S")
        except (ValueError, AttributeError):
            continue
        pairs.append((dt.replace(tzinfo=timezone.utc).timestamp(), key))
    if pairs:
        c.executemany(
            "UPDATE fetched_slices SET slice_ts = ? WHERE key = ?", pairs)
    return len(pairs)


def _known(known_at: float | None, joiner: str = "AND") -> tuple[str, tuple]:
    """SQL fragment + args restricting a read to what was ingested by an instant.

    Always on `ingested`, never on `ts`. An as-of read filtered on event time
    hands the analyzer rows that had not arrived yet — lookahead bias wearing a
    timestamp. Every as-of read in this module goes through here so that no call
    site can reinvent the filter against the wrong column.

    The fragment is appended to the WHERE clause and its arg belongs at the
    matching position in the tuple; a caller with a trailing LIMIT has to splice
    it in rather than append, since parameters bind in SQL text order.
    """
    if known_at is None:
        return "", ()
    return f" {joiner} ingested <= ?", (known_at,)


class Store:
    def __init__(self, cfg: Config = CONFIG) -> None:
        self.cfg = cfg
        cfg.ensure_dirs()
        self.path: Path = cfg.db_path
        with self._conn() as c:
            c.executescript(_SCHEMA)
            c.executescript(INTEL_SCHEMA)
            _migrate(c)
            from .workstation_schema import migrate
            migrate(c)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=30000")
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---- writes -----------------------------------------------------------

    def insert_events(self, events: Iterable[Event]) -> int:
        """Insert events, ignoring ones already seen. Returns count of new rows.

        Events older than the retention horizon are dropped here rather than
        written and pruned later. EONET keeps hazards "open" for months, so
        without this the same stale rows are re-inserted every sweep and
        deleted by every prune — churn that reads as new activity.
        """
        from .entities import extract

        cutoff = time.time() - self.cfg.retention_days * 86400
        fresh = [e for e in events if e.ts >= cutoff]
        if not fresh:
            return 0
        now = time.time()
        rows = [e.as_row() + (now,) + columns_from_raw(e.raw) for e in fresh]
        with self._conn() as c:
            # Work out which uids are genuinely new first: the search and entity
            # indexes have no uniqueness of their own, so re-indexing a seen
            # event would silently duplicate it.
            known = self._known_uids(c, [e.uid for e in fresh])
            new = []
            for e in fresh:
                # `known` only covers rows already in the DB; a collector that
                # returns the same uid twice in one batch would still double-index.
                if e.uid in known:
                    continue
                known.add(e.uid)
                new.append(e)
            columns = ("uid, ts, source, category, title, severity, lat, lon,"
                       " region, country, url, raw, ingested, "
                       + ", ".join(CAMEO_COLUMNS))
            marks = ",".join("?" * (13 + len(CAMEO_COLUMNS)))
            c.executemany(
                f"INSERT OR IGNORE INTO events ({columns}) VALUES ({marks})",
                rows,
            )
            if new:
                c.executemany("INSERT INTO events_fts (uid, title) VALUES (?,?)",
                              [(e.uid, e.title) for e in new])
                triples = [t for e in new
                           for t in extract(e.uid, e.source, e.title, e.country, e.raw)]
                if triples:
                    c.executemany(
                        "INSERT OR IGNORE INTO event_entities (uid, entity, kind)"
                        " VALUES (?,?,?)", triples)
            # Capture corrections even when the original event uid is unchanged.
            # Intelligence evidence and membership are committed with the event.
            from .intelligence import ingest
            ingest(c, fresh, now)
            return len(new)

    @staticmethod
    def _known_uids(c: sqlite3.Connection, uids: list[str]) -> set[str]:
        known: set[str] = set()
        for i in range(0, len(uids), 400):
            chunk = uids[i:i + 400]
            marks = ",".join("?" * len(chunk))
            known.update(r[0] for r in c.execute(
                f"SELECT uid FROM events WHERE uid IN ({marks})", chunk))
        return known

    def index_backlog(self, batch: int = 4000, log=lambda _m: None) -> int:
        """Index events that predate the search/entity tables.

        Paginated by rowid with a persisted watermark. An anti-join against the
        FTS table would look natural here and is quadratic — FTS5 cannot use an
        index on its UNINDEXED columns, so every probe rescans the whole table.
        """
        from .entities import extract_rows

        total = 0
        while True:
            with self._conn() as c:
                mark = c.execute(
                    "SELECT value FROM index_state WHERE key='backlog_rowid'"
                ).fetchone()
                last = int(mark[0]) if mark else 0
                rows = c.execute(
                    "SELECT rowid, uid, source, title, country, raw FROM events "
                    "WHERE rowid > ? ORDER BY rowid LIMIT ?", (last, batch)
                ).fetchall()
                if not rows:
                    return total
                c.executemany("INSERT INTO events_fts (uid, title) VALUES (?,?)",
                              [(r[1], r[3]) for r in rows])
                triples = list(extract_rows([r[1:] for r in rows]))
                if triples:
                    c.executemany(
                        "INSERT OR IGNORE INTO event_entities (uid, entity, kind)"
                        " VALUES (?,?,?)", triples)
                c.execute("INSERT OR REPLACE INTO index_state (key, value) VALUES"
                          " ('backlog_rowid', ?)", (str(rows[-1][0]),))
            total += len(rows)
            log(f"  indexed {total}")

    def backfill_cameo(self, batch: int = 4000, log=lambda _m: None) -> int:
        """Populate the promoted CAMEO columns for rows written before they existed.

        Same rowid-watermark pagination as index_backlog, for the same reason:
        an anti-join over 115k rows to find the unpopulated ones is quadratic.
        Extraction goes through cameo.columns_from_raw, the identical function
        the insert path uses, so backfilled history and live buckets can never
        parse the same payload two different ways.
        """
        assign = ", ".join(f"{name}=?" for name in CAMEO_COLUMNS)
        total = 0
        while True:
            with self._conn() as c:
                mark = c.execute(
                    "SELECT value FROM index_state WHERE key='cameo_rowid'"
                ).fetchone()
                last = int(mark[0]) if mark else 0
                rows = c.execute(
                    "SELECT rowid, raw FROM events WHERE rowid > ? "
                    "ORDER BY rowid LIMIT ?", (last, batch)
                ).fetchall()
                if not rows:
                    return total
                c.executemany(
                    f"UPDATE events SET {assign} WHERE rowid=?",
                    [columns_from_raw(raw) + (rowid,) for rowid, raw in rows],
                )
                c.execute("INSERT OR REPLACE INTO index_state (key, value) VALUES"
                          " ('cameo_rowid', ?)", (str(rows[-1][0]),))
            total += len(rows)
            log(f"  backfilled {total}")

    def repair_cameo(self, batch: int = 4000, log=lambda _m: None) -> int:
        """Fill any GDELT row the watermark pass cannot reach.

        The watermark in index_state is a rowid, and rowids are not permanently
        monotonic: SQLite reuses them once the highest row is deleted, which
        retention will eventually do. A row landing below the watermark would
        then never be revisited by backfill_cameo. This pass targets the actual
        condition instead of a position, so the store can always heal itself.
        A full scan of the events table is cheap at this scale and only runs
        when cameo_coverage reports a gap.
        """
        total = 0
        while True:
            with self._conn() as c:
                rows = c.execute(
                    "SELECT rowid, raw FROM events "
                    "WHERE source='gdelt' AND quad IS NULL ORDER BY rowid LIMIT ?",
                    (batch,)
                ).fetchall()
                if not rows:
                    return total
                assign = ", ".join(f"{name}=?" for name in CAMEO_COLUMNS)
                c.executemany(
                    f"UPDATE events SET {assign} WHERE rowid=?",
                    [columns_from_raw(raw) + (rowid,) for rowid, raw in rows],
                )
                # A GDELT row whose payload genuinely carries no quad would loop
                # forever here. Stop rather than spin.
                still = c.execute(
                    "SELECT COUNT(*) FROM events WHERE source='gdelt' AND quad IS NULL"
                ).fetchone()[0]
            total += len(rows)
            log(f"  repaired {total}")
            if still and len(rows) < batch:
                log(f"  {still} rows carry no quad in raw — left NULL")
                return total

    def ensure_cameo_indexes(self) -> None:
        """Build the indexes over the promoted columns.

        Called after the backfill, never before it: maintaining two indexes
        across 115k single-row UPDATEs is pure waste.
        """
        with self._conn() as c:
            c.executescript(_CAMEO_INDEXES)

    def cameo_coverage(self, known_at: float | None = None) -> dict:
        """How much of the GDELT corpus has the promoted columns populated."""
        clause, extra = _known(known_at)
        row = self.query(
            "SELECT COUNT(*), SUM(quad IS NOT NULL) FROM events"
            " WHERE source='gdelt'" + clause, extra
        )[0]
        total, populated = row[0] or 0, row[1] or 0
        return {
            "gdelt_rows": total,
            "populated": populated,
            "missing": total - populated,
            "fraction": round(populated / total, 6) if total else 0.0,
        }

    def reconcile_index(self, log=lambda _m: None) -> dict[str, int]:
        """Repair drift between events and the search index.

        Set difference rather than an anti-join, for the same FTS5 reason as
        index_backlog. Cheap at this scale and worth running after any manual
        surgery on the store.
        """
        from .entities import extract_rows

        with self._conn() as c:
            events = {r[0] for r in c.execute("SELECT uid FROM events")}
            indexed = {r[0] for r in c.execute("SELECT uid FROM events_fts")}
            missing, orphaned = events - indexed, indexed - events
            if missing:
                rows = []
                missing_list = list(missing)
                for i in range(0, len(missing_list), 400):
                    chunk = missing_list[i:i + 400]
                    marks = ",".join("?" * len(chunk))
                    rows += c.execute(
                        f"SELECT uid, source, title, country, raw FROM events"
                        f" WHERE uid IN ({marks})", chunk).fetchall()
                c.executemany("INSERT INTO events_fts (uid, title) VALUES (?,?)",
                              [(r[0], r[2]) for r in rows])
                triples = list(extract_rows(rows))
                if triples:
                    c.executemany(
                        "INSERT OR IGNORE INTO event_entities (uid, entity, kind)"
                        " VALUES (?,?,?)", triples)
            if orphaned:
                orphan_list = list(orphaned)
                for i in range(0, len(orphan_list), 400):
                    chunk = orphan_list[i:i + 400]
                    marks = ",".join("?" * len(chunk))
                    c.execute(f"DELETE FROM events_fts WHERE uid IN ({marks})", chunk)
                    c.execute(f"DELETE FROM event_entities WHERE uid IN ({marks})", chunk)
        log(f"reconciled: +{len(missing)} indexed, -{len(orphaned)} orphaned")
        return {"indexed": len(missing), "removed": len(orphaned)}

    def record_collector(
        self, name: str, ok: bool, count: int, error: str | None = None
    ) -> None:
        now = time.time()
        with self._conn() as c:
            c.execute(
                "INSERT INTO collector_state (name, last_run, last_ok, last_error,"
                " last_count, total_count) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(name) DO UPDATE SET "
                "  last_run=excluded.last_run,"
                "  last_ok=CASE WHEN ? THEN excluded.last_ok ELSE collector_state.last_ok END,"
                "  last_error=excluded.last_error,"
                "  last_count=excluded.last_count,"
                "  total_count=collector_state.total_count + excluded.last_count",
                (name, now, now if ok else None, error, count, count, ok),
            )

    # ---- observations ------------------------------------------------------

    def register_series(self, entries: Iterable[Series]) -> int:
        """Declare what a series_id means. Idempotent; refreshes `last_seen`."""
        rows = [(e.series_id, e.source, e.domain, e.unit, e.label) for e in entries]
        if not rows:
            return 0
        now = time.time()
        with self._conn() as c:
            c.executemany(
                "INSERT INTO series (series_id, source, domain, unit, label,"
                " first_seen, last_seen) VALUES (?,?,?,?,?,?,?)"
                " ON CONFLICT(series_id) DO UPDATE SET last_seen=excluded.last_seen,"
                " label=COALESCE(excluded.label, series.label)",
                [(sid, src, dom, unit, lab, now, now)
                 for sid, src, dom, unit, lab in rows],
            )
            return len(rows)

    def insert_observations(self, observations: Iterable[Observation]) -> int:
        """Append values, skipping ones that repeat what we already believe.

        A poller running faster than its source publishes would otherwise write
        an identical row every cycle. So a value is appended only when it
        differs from the newest value already recorded for that (series, ts) —
        which means a genuine restatement by the publisher *does* append, and
        the pair of rows is what lets an as-of read return what was known then
        rather than what is known now.

        `ingested` is stamped here rather than taken from the caller: a
        collector must not be able to backdate its own arrival.
        """
        obs = list(observations)
        if not obs:
            return 0
        now = time.time()
        written = 0
        with self._conn() as c:
            for o in obs:
                row = c.execute(
                    "SELECT value FROM observations WHERE series_id=? AND ts=?"
                    " ORDER BY ingested DESC LIMIT 1",
                    (o.series_id, o.ts),
                ).fetchone()
                if row is not None and row[0] == o.value:
                    continue
                cur = c.execute(
                    "INSERT OR IGNORE INTO observations"
                    " (series_id, ts, value, ingested) VALUES (?,?,?,?)",
                    (o.series_id, o.ts, o.value, now),
                )
                written += cur.rowcount
        return written

    def series_values(self, series_id: str, since_ts: float = 0.0,
                      until_ts: float | None = None,
                      known_at: float | None = None) -> list[tuple[float, float]]:
        """(ts, value) for one series, newest value per ts known at `known_at`.

        `known_at` filters on `ingested`, never on `ts`. Filtering on `ts` would
        hand a model rows that had not arrived yet — the lookahead error this
        table exists to make impossible.

        Named `known_at`, not `as_of`: the analyzer already publishes an `as_of`
        meaning the last complete bucket it anchored to, which is a different
        thing entirely. One name per concept.
        """
        args: list = [series_id, since_ts]
        sql = ["SELECT ts, value FROM observations o WHERE series_id=? AND ts >= ?"]
        if until_ts is not None:
            sql.append("AND ts <= ?")
            args.append(until_ts)
        if known_at is not None:
            sql.append("AND ingested <= ?")
            args.append(known_at)
        # One row per ts: the latest restatement that was known by `known_at`.
        sql.append("AND ingested = (SELECT MAX(ingested) FROM observations"
                   " WHERE series_id=o.series_id AND ts=o.ts")
        if known_at is not None:
            sql.append("AND ingested <= ?")
            args.append(known_at)
        sql.append(") ORDER BY ts")
        return [(r[0], r[1]) for r in self.query(" ".join(sql), tuple(args))]

    def list_series(self, domain: str | None = None,
                    source: str | None = None) -> list[dict]:
        """Registry entries with their observation counts and coverage."""
        sql = ["SELECT s.series_id, s.source, s.domain, s.unit, s.label,"
               " COUNT(o.ts), MIN(o.ts), MAX(o.ts)",
               "FROM series s LEFT JOIN observations o USING (series_id)"]
        where, args = [], []
        if domain:
            where.append("s.domain = ?")
            args.append(domain)
        if source:
            where.append("s.source = ?")
            args.append(source)
        if where:
            sql.append("WHERE " + " AND ".join(where))
        sql.append("GROUP BY s.series_id ORDER BY s.domain, s.series_id")
        cols = "series_id source domain unit label points first_ts last_ts".split()
        return [dict(zip(cols, r)) for r in self.query(" ".join(sql), tuple(args))]

    def observation_coverage(self) -> dict:
        """Per-domain totals, for reporting an empty domain as empty."""
        rows = self.query(
            "SELECT s.domain, COUNT(DISTINCT s.series_id), COUNT(o.ts)"
            " FROM series s LEFT JOIN observations o USING (series_id)"
            " GROUP BY s.domain ORDER BY s.domain")
        return {d: {"series": n, "points": p} for d, n, p in rows}

    def mark_slice(self, key: str, slice_ts: float | None = None) -> None:
        """Record that a slice is ingested.

        `slice_ts` is the instant the slice covers, which is what retention has
        to key on — a backfilled slice is downloaded today but describes a
        moment weeks ago. Callers that omit it leave it NULL and `_heal_slice_ts`
        derives it from the key on the next Store construction.
        """
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO fetched_slices (key, fetched, slice_ts)"
                " VALUES (?,?,?)",
                (key, time.time(), slice_ts),
            )

    def have_slice(self, key: str) -> bool:
        with self._conn() as c:
            row = c.execute(
                "SELECT 1 FROM fetched_slices WHERE key=?", (key,)
            ).fetchone()
        return row is not None

    def prune(self, days: int | None = None) -> int:
        """Apply retention.

        Slice markers are pruned with the events they produced, keyed on the
        slice's own instant rather than on when it was downloaded. Keying on
        the download time was wrong for every backfilled marker: those all
        carry today's `fetched` while describing a moment weeks back, so the
        marker outlived its events and `prune --days 7` left a window with no
        events that a re-run would skip as already fetched — a permanent hole.
        Erring the other way is cheap: a marker dropped while its events
        survive costs one re-fetch, and inserts dedupe on uid.
        Orbital telemetry is display-only and excluded from analysis, so it
        gets a much shorter life than real events.
        """
        cutoff = time.time() - (days or self.cfg.retention_days) * 86400
        orbital_cutoff = time.time() - 2 * 86400
        with self._conn() as c:
            # A long-running writer that predates the column keeps adding NULL
            # markers after this process constructed its Store, so heal here
            # too rather than trusting the one at startup.
            _heal_slice_ts(c)
            stale = [r[0] for r in c.execute(
                "SELECT uid FROM events WHERE ts < ?", (cutoff,))]
            removed = c.execute("DELETE FROM events WHERE ts < ?", (cutoff,)).rowcount
            for i in range(0, len(stale), 400):
                chunk = stale[i:i + 400]
                marks = ",".join("?" * len(chunk))
                c.execute(f"DELETE FROM events_fts WHERE uid IN ({marks})", chunk)
                c.execute(f"DELETE FROM event_entities WHERE uid IN ({marks})", chunk)
            removed += c.execute(
                "DELETE FROM events WHERE category = 'orbital' AND ts < ?",
                (orbital_cutoff,),
            ).rowcount
            c.execute("DELETE FROM fetched_slices"
                      " WHERE COALESCE(slice_ts, fetched) < ?", (cutoff,))
            c.execute('''DELETE FROM intel_retained_text WHERE evidence_id IN
                (SELECT i.id FROM intel_evidence i WHERE NOT EXISTS
                 (SELECT 1 FROM events e WHERE e.uid=i.uid))''')
            return removed

    # ---- reads ------------------------------------------------------------

    def query(self, sql: str, args: Sequence = ()) -> list[tuple]:
        with self._conn() as c:
            return c.execute(sql, args).fetchall()

    def events_since(self, since_ts: float, limit: int = 5000,
                     known_at: float | None = None) -> list[dict]:
        clause, extra = _known(known_at)
        rows = self.query(
            "SELECT uid, ts, source, category, title, severity, lat, lon, region,"
            " country, url FROM events WHERE ts >= ?" + clause +
            " ORDER BY ts DESC LIMIT ?",
            (since_ts,) + extra + (limit,),
        )
        cols = (
            "uid ts source category title severity lat lon region country url"
        ).split()
        return [dict(zip(cols, r)) for r in rows]

    def wire_events(self, since_ts: float, limit: int = 300,
                    known_at: float | None = None) -> list[dict]:
        """RSS items with their outlet, for the briefing.

        events_since deliberately does not return `raw`; the briefing needs the
        outlet to keep one prolific publisher from supplying every card, so it
        is projected out here rather than by parsing JSON downstream.
        """
        clause, extra = _known(known_at)
        rows = self.query(
            "SELECT uid, ts, source, category, title, severity, lat, lon, region,"
            " country, url, json_extract(raw,'$.feed'),"
            " json_extract(raw,'$.outlet_kind'), json_extract(raw,'$.image') "
            "FROM events WHERE source='rss' AND ts >= ?" + clause +
            " ORDER BY ts DESC LIMIT ?",
            (since_ts,) + extra + (limit,),
        )
        cols = ("uid ts source category title severity lat lon region country url"
                " outlet outlet_kind image").split()
        return [dict(zip(cols, r)) for r in rows]

    def set_rss_images(self, pairs: list[tuple[str, str]]) -> int:
        """Attach thumbnail URLs to RSS rows stored before the field existed.

        Insert dedupes on uid, so simply re-collecting a feed will not update an
        existing row's payload. Patching `raw` in place is the only way to give
        history photos without deleting and re-ingesting it.
        """
        if not pairs:
            return 0
        with self._conn() as c:
            c.executemany(
                "UPDATE events SET raw = json_set(raw, '$.image', ?) "
                "WHERE uid = ? AND source='rss' "
                "AND json_extract(raw, '$.image') IS NULL",
                [(url, uid) for uid, url in pairs],
            )
            return c.total_changes

    def event(self, uid: str, known_at: float | None = None) -> dict | None:
        """One event by uid, or None. What a plotted point resolves to.

        `known_at` is honoured for the same reason every other as-of read
        honours it: a point plotted on a replayed snapshot must not open a row
        the installation had not collected by that instant. Returning it would
        be lookahead wearing a timestamp, which is exactly what `_known` exists
        to prevent.
        """
        clause, extra = _known(known_at)
        rows = self.query(
            "SELECT uid, ts, source, category, title, severity, lat, lon, region,"
            " country, url FROM events WHERE uid = ?" + clause + " LIMIT 1",
            (uid,) + extra,
        )
        if not rows:
            return None
        cols = "uid ts source category title severity lat lon region country url".split()
        return dict(zip(cols, rows[0]))

    def physical_events(self, since_ts: float, limit: int = 200,
                        known_at: float | None = None) -> list[dict]:
        """Instrument and agency reports — the feeds nobody has to choose to cover."""
        clause, extra = _known(known_at)
        rows = self.query(
            "SELECT uid, ts, source, category, title, severity, lat, lon, region,"
            " country, url FROM events "
            "WHERE source IN ('usgs','gdacs','eonet','swpc') AND ts >= ?" + clause +
            " ORDER BY severity DESC, ts DESC LIMIT ?",
            (since_ts,) + extra + (limit,),
        )
        cols = "uid ts source category title severity lat lon region country url".split()
        return [dict(zip(cols, r)) for r in rows]

    def bucket_counts(
        self, since_ts: float, bucket_s: int, known_at: float | None = None
    ) -> list[tuple[int, str, str, int, float]]:
        """(bucket_start, region, category, count, mean_severity) tuples.

        `known_at` replays the read as of an instant: only the rows this
        installation had already ingested by then. See `_known`.
        """
        clause, extra = _known(known_at)
        return self.query(
            "SELECT CAST(ts / ? AS INTEGER) * ? AS b, region, category,"
            " COUNT(*), AVG(severity) "
            "FROM events WHERE ts >= ? AND category != 'orbital'" + clause +
            " GROUP BY b, region, category ORDER BY b",
            (bucket_s, bucket_s, since_ts) + extra,
        )

    def quad_buckets(
        self, since_ts: float, bucket_s: int, known_at: float | None = None
    ) -> list[tuple[int, str, int, int, int, int, float | None, float | None]]:
        """Per (bucket, region) CAMEO mix over the GDELT rows.

        Returns (bucket_start, region, slices, n_total, n_quad, n_material,
                 mean_goldstein_material, mean_tone).

        `slices` is the number of distinct GDELT 15-minute export stamps that
        landed in the bucket. The poller misses a slice whenever a run lands
        after the next export replaced lastupdate.txt, and a bucket built from
        one slice instead of four looks exactly like a region going quiet. Any
        volume comparison has to gate on this; a ratio does not, since the mix
        inside a slice is unaffected by how many slices arrived.

        `n_total` and `n_quad` come from the same row set on purpose. If the
        backfill is incomplete, taking the numerator from populated rows and the
        denominator from all rows would quietly deflate material_share for older
        buckets — a fabricated baseline arriving through a side door. The caller
        compares the two and refuses buckets that are not fully populated.

        Goldstein is averaged over material-conflict rows only. Averaged over
        everything it would largely restate material_share, since quad=4 rows
        carry systematically negative Goldstein; conditioned on quad=4 it answers
        a genuinely separate question — how severe the material events are.
        """
        clause, extra = _known(known_at)
        return self.query(
            "SELECT CAST(ts / ? AS INTEGER) * ? AS b, region,"
            " COUNT(DISTINCT ts),"
            " COUNT(*),"
            " SUM(quad IS NOT NULL),"
            " SUM(quad = 4),"
            " AVG(goldstein) FILTER (WHERE quad = 4),"
            " AVG(tone) "
            "FROM events WHERE source='gdelt' AND ts >= ?" + clause +
            " GROUP BY b, region ORDER BY b",
            (bucket_s, bucket_s, since_ts) + extra,
        )

    def gdelt_slice_coverage(self, since_ts: float, bucket_s: int,
                             known_at: float | None = None) -> dict[int, int]:
        """How many distinct GDELT export slices landed in each bucket.

        Counted across all regions on purpose. Per-region it would measure how
        sparse a region is — a quiet region simply has no rows in some slices —
        rather than whether the poller collected the hour.
        """
        clause, extra = _known(known_at)
        return {
            int(b): int(n) for b, n in self.query(
                "SELECT CAST(ts / ? AS INTEGER) * ? AS b, COUNT(DISTINCT ts) "
                "FROM events WHERE source='gdelt' AND ts >= ?" + clause +
                " GROUP BY b",
                (bucket_s, bucket_s, since_ts) + extra,
            )
        }

    def totals(self, known_at: float | None = None) -> dict:
        clause, extra = _known(known_at, joiner="WHERE")
        row = self.query(
            "SELECT COUNT(*), MIN(ts), MAX(ts) FROM events" + clause, extra
        )[0]
        by_source = dict(
            self.query("SELECT source, COUNT(*) FROM events" + clause +
                       " GROUP BY source", extra)
        )
        return {
            "events": row[0] or 0,
            "first_ts": row[1],
            "last_ts": row[2],
            "by_source": by_source,
        }

    def collector_states(self) -> list[dict]:
        rows = self.query(
            "SELECT name, last_run, last_ok, last_error, last_count, total_count"
            " FROM collector_state ORDER BY name"
        )
        cols = "name last_run last_ok last_error last_count total_count".split()
        return [dict(zip(cols, r)) for r in rows]
