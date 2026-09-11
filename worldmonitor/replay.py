"""As-of replay: recompute the report as this installation would have seen it.

Every prediction and backtest the monitor emits is only worth the instant it was
computed as-of. `analyze()` has always taken a `now`, so recomputing the past was
already nearly free — but it read the whole database while doing it, which means
every historical recompute was handed rows that had not arrived yet. That is
lookahead bias, and it silently inflates any skill number derived from it.

The fix is one rule, enforced in `store._known`: **filter on `ingested`, never on
`ts`**. An event carries both the moment it happened and the moment it landed
here; only the second one says what was knowable.

The rule is necessary and not sufficient, because a correct as-of read of an
incomplete history still produces a confident-looking report. Two ways that
happens here, both of which this module refuses rather than renders:

  - **The backfill cluster.** `backfill` downloads weeks of GDELT slices in one
    afternoon, so thousands of rows spanning weeks share one `ingested` instant.
    Replay to any moment before that instant and GDELT correctly returns almost
    nothing — and the analyzer, which cannot tell silence from absence, reports a
    world that went quiet. The events were real; our knowledge of them was not.
  - **The retention edge.** `prune` deletes events past `retention_days`. Replay
    to an instant whose baseline window reaches behind that edge and the early
    window is empty for the same non-reason.

So a replay is gated on whether the corpus can actually support one, per source,
and the gate reports what it found instead of a yes/no. `--force` renders anyway;
the block travels with the document either way, so a consumer that ignored the
refusal cannot also lose the reason.

What is deliberately *not* replayed: collector health (`coverage.collectors`) is
live state with no history behind it, and the media cache holds whatever has been
fetched since. Both are labelled in the output rather than faked.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from .config import CONFIG, Config
from .store import Store

# Below this share of the window's hours carrying at least one row that was
# known at the instant, a source's history is a hole rather than a lull.
MIN_HOUR_COVERAGE = 0.90

# Hourly is coarse enough that ordinary ingest lag does not register as a gap and
# fine enough that a backfill cluster does. The analyzer's own 15-minute grid
# would flag the normal 15-to-30-minute GDELT publish lag as a defect.
PROBE_BUCKET_S = 3600


class ReplayRefused(Exception):
    """The corpus cannot support a replay to this instant.

    Carries the full feasibility block, so a caller can print the reasons
    without recomputing them.
    """

    def __init__(self, feasibility: dict[str, Any]) -> None:
        super().__init__("; ".join(feasibility["reasons"]) or "replay refused")
        self.feasibility = feasibility


def parse_instant(text: str | float | int) -> float:
    """Epoch seconds from an epoch, or from an ISO 8601 instant.

    A naive timestamp is read as UTC, matching every other time in this project.
    """
    if isinstance(text, (int, float)):
        return _valid_instant(float(text))
    raw = str(text).strip()
    try:
        numeric = float(raw)
    except ValueError:
        pass
    else:
        return _valid_instant(numeric)
    iso = raw.replace("Z", "+00:00").replace(" ", "T", 1)
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return _valid_instant(dt.timestamp())


def _valid_instant(value: float) -> float:
    """Keep timestamps finite and within the supported UTC calendar."""
    import math
    if not math.isfinite(value) or not 0 <= value <= 253402300799:
        raise ValueError("instant must be between 1970 and 9999 UTC")
    return value


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _source_probe(store: Store, start: float, end: float, at: float) -> list[dict]:
    """Per source: how much of the window was already ingested at `at`.

    Hour coverage, not row completeness, is the headline. Rows arrive with lag
    even in normal operation, so a row count taken as-of always trails; what
    distinguishes a hole from lag is whether whole hours of the window have no
    known rows at all.
    """
    rows = store.query(
        "SELECT source,"
        " COUNT(DISTINCT CAST(ts / ? AS INTEGER)),"
        " COUNT(DISTINCT CASE WHEN ingested <= ? THEN CAST(ts / ? AS INTEGER) END),"
        " COUNT(*),"
        " SUM(ingested <= ?),"
        " MIN(CASE WHEN ingested <= ? THEN ts END),"
        " MAX(CASE WHEN ingested <= ? THEN ts END)"
        " FROM events WHERE ts >= ? AND ts <= ? GROUP BY source ORDER BY source",
        (PROBE_BUCKET_S, at, PROBE_BUCKET_S, at, at, at, start, end),
    )
    out: list[dict] = []
    for src, hours_now, hours_known, rows_now, rows_known, first, last in rows:
        hours_now = int(hours_now or 0)
        hours_known = int(hours_known or 0)
        rows_known = int(rows_known or 0)
        cover = (hours_known / hours_now) if hours_now else 0.0
        if rows_known == 0:
            verdict = "absent"
        elif cover < MIN_HOUR_COVERAGE:
            verdict = "structurally_thin"
        else:
            verdict = "ok"
        out.append({
            "source": src,
            "rows_in_window_now": int(rows_now or 0),
            "rows_known_at": rows_known,
            "hours_in_window_now": hours_now,
            "hours_known_at": hours_known,
            "hour_coverage": round(cover, 4),
            "first_known_ts": first,
            "first_known_iso": iso(first),
            "last_known_ts": last,
            "last_known_iso": iso(last),
            "verdict": verdict,
        })
    return out


def feasibility(store: Store, cfg: Config = CONFIG, at: float | None = None,
                now: float | None = None) -> dict[str, Any]:
    """Can the corpus support a replay to `at`? Report per source, then rule.

    The window probed is the analyzer's own baseline window anchored on `at`, so
    the answer is about the data the replay will actually read rather than about
    the database in general.
    """
    now = now or time.time()
    at = at if at is not None else now
    bucket_s = cfg.bucket_minutes * 60
    end = (at // bucket_s * bucket_s) - bucket_s
    start = (end - cfg.baseline_hours * 3600) // bucket_s * bucket_s
    retention_floor = now - cfg.retention_days * 86400

    corpus = store.query(
        "SELECT MIN(ingested), MAX(ingested), MIN(ts), MAX(ts), COUNT(*) FROM events"
    )[0]
    first_ingest, last_ingest, first_ts, _last_ts, total = corpus

    reasons: list[str] = []
    warnings: list[str] = []

    if at > now:
        reasons.append(
            f"at={iso(at)} is in the future; the monitor cannot replay what it "
            "has not collected")
    if not total:
        reasons.append("the event store is empty; there is nothing to replay")
    elif first_ingest is not None and at < first_ingest:
        reasons.append(
            f"at={iso(at)} precedes this installation's first ingest "
            f"({iso(first_ingest)}); nothing had been collected yet")

    if first_ts is not None and start < first_ts:
        warnings.append(
            f"the baseline window opens at {iso(start)}, before the corpus "
            f"begins ({iso(first_ts)}); the early window is empty because "
            "nothing was ever stored for it, not because the world was quiet")
    if start < retention_floor:
        warnings.append(
            f"the baseline window opens at {iso(start)}, behind the "
            f"{cfg.retention_days}-day retention floor ({iso(retention_floor)}); "
            "events there may already have been pruned")

    sources = _source_probe(store, start, end, at) if total else []
    absent = [s["source"] for s in sources if s["verdict"] == "absent"]
    thin = [s["source"] for s in sources if s["verdict"] == "structurally_thin"]

    # The dominant source drives the posture index and is the sole input to the
    # escalation axis, so its verdict is the report's verdict.
    dominant = max(sources, key=lambda s: s["rows_in_window_now"], default=None)
    if dominant and dominant["verdict"] != "ok":
        reasons.append(
            f"{dominant['source']} is the window's dominant source "
            f"({dominant['rows_in_window_now']} rows) and is "
            f"{dominant['verdict']} as of {iso(at)}: "
            f"{dominant['hours_known_at']}/{dominant['hours_in_window_now']} "
            "hours carry a row that had been ingested by then. Backfilled rows "
            "share one ingest instant, so a replay before it renders collection "
            "as calm")
    for s in sources:
        if s["verdict"] == "absent" and s is not dominant:
            warnings.append(
                f"{s['source']} had ingested nothing in this window by "
                f"{iso(at)} ({s['rows_in_window_now']} rows are known now); it "
                "will be silent in the replay")
        elif s["verdict"] == "structurally_thin" and s is not dominant:
            warnings.append(
                f"{s['source']} covers only {s['hours_known_at']}/"
                f"{s['hours_in_window_now']} hours as of {iso(at)}")

    return {
        "at": at,
        "at_iso": iso(at),
        "requested_now": now,
        "window_start": start,
        "window_start_iso": iso(start),
        "window_end": end,
        "window_end_iso": iso(end),
        "window_hours": cfg.baseline_hours,
        "ok": not reasons,
        "verdict": "ok" if not reasons else "refused",
        "reasons": reasons,
        "warnings": warnings,
        "sources": sources,
        "sources_absent": absent,
        "sources_thin": thin,
        "corpus": {
            "events": total or 0,
            "first_ingest": first_ingest,
            "first_ingest_iso": iso(first_ingest),
            "last_ingest": last_ingest,
            "last_ingest_iso": iso(last_ingest),
            "retention_floor": retention_floor,
            "retention_floor_iso": iso(retention_floor),
        },
        "method": (
            "reads are filtered on ingested <= at, never on ts; a source is "
            f"structurally_thin below {MIN_HOUR_COVERAGE:.0%} hour coverage and "
            "absent at zero known rows"),
        "not_replayed": [
            "coverage.collectors is live collector health; it has no history",
            "briefing thumbnails resolve against today's media cache",
        ],
    }


def build_replayed_snapshot(store: Store, cfg: Config = CONFIG, at: float | None = None,
                            force: bool = False,
                            now: float | None = None) -> dict[str, Any]:
    """A full snapshot document as of `at`, or refuse and say why.

    Imported here rather than at module scope: `snapshot` imports the analyzer,
    the escalation model and the narrative layer, and `feasibility` is useful on
    its own without paying for any of them.
    """
    from .snapshot import build

    check = feasibility(store, cfg, at, now=now)
    if not check["ok"] and not force:
        raise ReplayRefused(check)
    doc = build(store, cfg, now=check["at"], known_at=check["at"])
    doc["replay"] = {**check, "forced": bool(force and not check["ok"])}
    return doc
