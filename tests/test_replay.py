"""Verify as-of replay against a store with controlled ingest times.

Run it directly: `.venv/bin/python tests/test_replay.py`. No test framework —
the project has none, and this needs none.

The live database cannot test this. Every row in it arrived in one backfill
cluster, so it exercises the refusal path and nothing else; a store where `ts`
and `ingested` are deliberately separated is the only way to see the filter
actually withhold rows. That separation is the whole feature.
"""
import sqlite3
import tempfile
from pathlib import Path

from worldmonitor.config import Config
from worldmonitor.store import Store
from worldmonitor.analyzer import analyze
from worldmonitor import replay

HOUR = 3600
NOW = 1_788_700_000.0          # fixed, so the run is reproducible
SPAN_H = 72                    # hours of synthetic history


def make_store(tmp: Path, ingest_fn, rows_per_hour=40) -> Store:
    """Hourly GDELT-shaped rows; `ingest_fn(ts)` decides when each one arrived."""
    cfg = Config(data_dir=tmp)
    cfg.ensure_dirs()
    store = Store(cfg)
    rows = []
    n = 0
    for h in range(SPAN_H, 0, -1):
        ts_base = NOW - h * HOUR
        for i in range(rows_per_hour):
            ts = ts_base + i * (HOUR / rows_per_hour)
            region = "EUROPE" if i % 2 else "MIDDLE_EAST"
            quad = 4 if i % 3 == 0 else 1
            n += 1
            rows.append((
                f"t{n}", ts, "gdelt", "conflict", f"synthetic {n}", 0.4,
                50.0 if region == "EUROPE" else 33.0, 10.0, region, None, None,
                "{}", ingest_fn(ts), quad, "19", -5.0, -2.0, 6, 3, "AAA", "BBB",
            ))
    with sqlite3.connect(store.cfg.db_path) as c:
        c.executemany(
            "INSERT INTO events (uid, ts, source, category, title, severity, lat,"
            " lon, region, country, url, raw, ingested, quad, root, goldstein,"
            " tone, mentions, num_sources, actor1, actor2)"
            " VALUES (" + ",".join("?" * 21) + ")", rows)
    return store, cfg


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  {detail}" if detail else ""))
    assert cond, label


# ---------------------------------------------------------------- scenario A
# Normal live operation: every row lands ~20 minutes after it happened.
print("\nA. live ingest (ts + 20min) — replay should be supported")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    store, cfg = make_store(Path(td), lambda ts: ts + 20 * 60)
    at = NOW - 12 * HOUR

    full = store.bucket_counts(NOW - 72 * HOUR, 900)
    asof = store.bucket_counts(NOW - 72 * HOUR, 900, known_at=at)
    n_full = sum(r[3] for r in full)
    n_asof = sum(r[3] for r in asof)
    check("as-of read is a strict subset", 0 < n_asof < n_full, f"{n_asof} of {n_full}")

    # Nothing ingested after `at` may appear. This is the lookahead assertion.
    late = store.query(
        "SELECT COUNT(*) FROM events WHERE ingested > ? AND ts <= ?", (at, at))[0][0]
    latest_ts = max((r[0] for r in asof), default=0)
    check("no row ingested after the cutoff is visible", latest_ts <= at,
          f"latest bucket {latest_ts:.0f} <= at {at:.0f}; {late} rows were withheld")

    f = replay.feasibility(store, cfg, at, now=NOW)
    check("feasibility ok", f["ok"], f["verdict"])
    gd = next(s for s in f["sources"] if s["source"] == "gdelt")
    check("gdelt hour coverage full", gd["hour_coverage"] >= 0.9,
          f"{gd['hours_known_at']}/{gd['hours_in_window_now']}")

    # The bias the feature exists to remove: same `now`, with and without a cutoff.
    blind = analyze(store, cfg, now=at)                 # today's knowledge, past clock
    honest = analyze(store, cfg, now=at, known_at=at)   # what was knowable then
    check("known_at recorded in the report", honest["known_at"] == at)
    check("lookahead read more events than were knowable",
          blind["coverage"]["events_total"] > honest["coverage"]["events_total"],
          f"{blind['coverage']['events_total']} vs {honest['coverage']['events_total']}")

# ---------------------------------------------------------------- scenario B
# The documented failure: a backfill drops weeks of history in at one instant.
print("\nB. backfill cluster (all rows ingested at once) — replay must refuse")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    cluster = NOW - 30 * 60
    store, cfg = make_store(Path(td), lambda ts: cluster)
    at = NOW - 12 * HOUR

    f = replay.feasibility(store, cfg, at, now=NOW)
    check("refused", not f["ok"] and f["verdict"] == "refused")
    check("reason names the first ingest",
          any("precedes this installation's first ingest" in r for r in f["reasons"]),
          f["reasons"][0][:80])

    try:
        replay.build_replayed_snapshot(store, cfg, at, now=NOW)
        check("raises ReplayRefused", False)
    except replay.ReplayRefused as exc:
        check("raises ReplayRefused", True, str(exc)[:60])

    doc = replay.build_replayed_snapshot(store, cfg, at, force=True, now=NOW)
    check("--force renders anyway", doc["known_at"] == at)
    check("--force keeps the refusal attached",
          doc["replay"]["forced"] and not doc["replay"]["ok"])

    # And the replay it would have rendered really is the fake lull.
    check("forced replay sees nothing", doc["coverage"]["events_total"] == 0,
          "which is exactly why it is refused by default")

    # After the cluster lands, replay works again.
    f2 = replay.feasibility(store, cfg, NOW - 5 * 60, now=NOW)
    check("replay after the cluster is fine", f2["ok"], f2["verdict"])

# ---------------------------------------------------------------- scenario C
# One source backfilled, another live: the dominant source rules the verdict.
print("\nC. mixed — a thin non-dominant source warns, does not refuse")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    store, cfg = make_store(Path(td), lambda ts: ts + 20 * 60)
    at = NOW - 12 * HOUR
    # A handful of usgs rows that all arrived only in the last half hour.
    with sqlite3.connect(store.cfg.db_path) as c:
        c.executemany(
            "INSERT INTO events (uid, ts, source, category, title, severity, lat,"
            " lon, region, country, url, raw, ingested)"
            " VALUES (" + ",".join("?" * 13) + ")",
            [(f"q{i}", NOW - (i + 1) * HOUR, "usgs", "seismic", f"M5.{i}", 0.5,
              38.0, 22.0, "EUROPE", None, None, "{}", NOW - 30 * 60)
             for i in range(30)])

    f = replay.feasibility(store, cfg, at, now=NOW)
    check("still ok — gdelt dominates and is healthy", f["ok"], f["verdict"])
    check("usgs reported absent", "usgs" in f["sources_absent"], str(f["sources_absent"]))
    check("and warned about, not hidden",
          any("usgs" in w for w in f["warnings"]), f["warnings"][-1][:70])

# ---------------------------------------------------------------- scenario D
print("\nD. guards")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    store, cfg = make_store(Path(td), lambda ts: ts + 20 * 60)
    f = replay.feasibility(store, cfg, NOW + HOUR, now=NOW)
    check("future refused", not f["ok"] and any("future" in r for r in f["reasons"]))

    f = replay.feasibility(store, cfg, NOW - 71 * HOUR, now=NOW)
    check("window before the corpus warns",
          any("before the corpus begins" in w for w in f["warnings"]),
          str(f["warnings"])[:80])

    for text, want in [("1788700000", NOW),
                       ("2026-09-06T12:00:00Z", 1788696000.0),
                       ("2026-09-06 12:00:00", 1788696000.0)]:
        got = replay.parse_instant(text)
        check(f"parse {text!r}", got == want, f"{got}")

print("\nall checks passed")
