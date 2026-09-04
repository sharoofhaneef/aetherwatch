"""SQLite persistence. WAL mode so the poller can write while a UI reads."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from .config import CONFIG, Config
from .model import Event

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
    ingested  REAL NOT NULL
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

-- Marks GDELT 15-minute slices already ingested, so backfill is resumable.
CREATE TABLE IF NOT EXISTS fetched_slices (
    key     TEXT PRIMARY KEY,
    fetched REAL NOT NULL
);
"""


class Store:
    def __init__(self, cfg: Config = CONFIG) -> None:
        self.cfg = cfg
        cfg.ensure_dirs()
        self.path: Path = cfg.db_path
        with self._conn() as c:
            c.executescript(_SCHEMA)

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
        rows = [e.as_row() + (time.time(),) for e in fresh]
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
            c.executemany(
                "INSERT OR IGNORE INTO events "
                "(uid, ts, source, category, title, severity, lat, lon, region,"
                " country, url, raw, ingested) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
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

    def mark_slice(self, key: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO fetched_slices (key, fetched) VALUES (?,?)",
                (key, time.time()),
            )

    def have_slice(self, key: str) -> bool:
        with self._conn() as c:
            row = c.execute(
                "SELECT 1 FROM fetched_slices WHERE key=?", (key,)
            ).fetchone()
        return row is not None

    def prune(self, days: int | None = None) -> int:
        """Apply retention.

        Slice markers are pruned with the events they produced, otherwise a
        backfill could never re-heal a window it had already marked fetched.
        Orbital telemetry is display-only and excluded from analysis, so it
        gets a much shorter life than real events.
        """
        cutoff = time.time() - (days or self.cfg.retention_days) * 86400
        orbital_cutoff = time.time() - 2 * 86400
        with self._conn() as c:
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
            c.execute("DELETE FROM fetched_slices WHERE fetched < ?", (cutoff,))
            return removed

    # ---- reads ------------------------------------------------------------

    def query(self, sql: str, args: Sequence = ()) -> list[tuple]:
        with self._conn() as c:
            return c.execute(sql, args).fetchall()

    def events_since(self, since_ts: float, limit: int = 5000) -> list[dict]:
        rows = self.query(
            "SELECT uid, ts, source, category, title, severity, lat, lon, region,"
            " country, url FROM events WHERE ts >= ? ORDER BY ts DESC LIMIT ?",
            (since_ts, limit),
        )
        cols = (
            "uid ts source category title severity lat lon region country url"
        ).split()
        return [dict(zip(cols, r)) for r in rows]

    def bucket_counts(
        self, since_ts: float, bucket_s: int
    ) -> list[tuple[int, str, str, int, float]]:
        """(bucket_start, region, category, count, mean_severity) tuples."""
        return self.query(
            "SELECT CAST(ts / ? AS INTEGER) * ? AS b, region, category,"
            " COUNT(*), AVG(severity) "
            "FROM events WHERE ts >= ? AND category != 'orbital' "
            "GROUP BY b, region, category ORDER BY b",
            (bucket_s, bucket_s, since_ts),
        )

    def totals(self) -> dict:
        row = self.query(
            "SELECT COUNT(*), MIN(ts), MAX(ts) FROM events"
        )[0]
        by_source = dict(
            self.query("SELECT source, COUNT(*) FROM events GROUP BY source")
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
