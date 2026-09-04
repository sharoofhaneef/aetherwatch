"""Snapshot publication — the contract with downstream consumers.

The sentinel layer reads this file and nothing else. Writes are atomic
(tmp + os.replace) so a reader never sees a half-written document, matching
the pattern AetherSense uses for presence.json.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from . import CALLSIGN, SNAPSHOT_SCHEMA_VERSION, __version__
from .analyzer import analyze
from .config import CONFIG, Config
from .store import Store


def build(store: Store, cfg: Config = CONFIG, now: float | None = None) -> dict[str, Any]:
    now = now or time.time()
    report = analyze(store, cfg, now)
    recent = store.events_since(now - 3600, limit=200)
    # GDELT re-reports the same actor pair from many outlets, and its volume is
    # US-skewed, so a straight severity sort fills the feed with one region
    # saying the same thing five times. Dedupe on the actor/headline text and
    # cap each region, so the panel shows the world rather than the loudest wire.
    feed: list[dict] = []
    seen_titles: set[str] = set()
    per_region: dict[str, int] = {}
    for e in sorted(recent, key=lambda e: (-e["severity"], -e["ts"])):
        if e["category"] == "orbital":
            continue
        key = e["title"].split("@")[0].strip().lower()[:60]
        if key in seen_titles:
            continue
        region = e["region"]
        if per_region.get(region, 0) >= 6:
            continue
        seen_titles.add(key)
        per_region[region] = per_region.get(region, 0) + 1
        feed.append(e)
    orbital = next((e for e in recent if e["category"] == "orbital"), None)

    # Plot layer: a wider, thinner slice than the feed list, so the map shows
    # the shape of the last few hours rather than only the last sweep.
    map_points = [
        {"lat": e["lat"], "lon": e["lon"], "severity": round(e["severity"], 3),
         "category": e["category"]}
        for e in sorted(store.events_since(now - 6 * 3600, limit=4000),
                        key=lambda e: e["severity"])
        if e["lat"] is not None and e["category"] != "orbital"
    ][-500:]

    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "callsign": CALLSIGN,
        "producer": f"worldmonitor/{__version__}",
        "generated_at": now,
        "generated_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "as_of": report["as_of"],
        "as_of_note": report["as_of_note"],
        "posture": report["posture"],
        "hotspots": report["hotspots"],
        "anomalies": report["anomalies"],
        "forecasts": report["forecasts"],
        "correlations": report["correlations"],
        "regions": report["regions"],
        "coverage": report["coverage"],
        "top_events_1h": feed[:40],
        "map_points": map_points,
        "orbital": orbital,
        "consumer_notes": [
            "all numbers derive from this installation's persisted history",
            "forecasts with status != 'ok' carry no usable number by design",
            "posture.index is a relative dial, not an absolute danger measure",
        ],
    }


def write(store: Store, cfg: Config = CONFIG) -> Path:
    doc = build(store, cfg)
    cfg.ensure_dirs()
    target = cfg.snapshot_path
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, default=str))
    os.replace(tmp, target)
    return target


def read(cfg: Config = CONFIG) -> dict[str, Any] | None:
    try:
        return json.loads(cfg.snapshot_path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
