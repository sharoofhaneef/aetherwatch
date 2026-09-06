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
from .escalation import analyze_escalation
from .narrative import build_briefing
from .store import Store


def build(store: Store, cfg: Config = CONFIG, now: float | None = None) -> dict[str, Any]:
    now = now or time.time()
    report = analyze(store, cfg, now)
    # Scored on its own hourly grid, so it carries its own as_of rather than
    # borrowing the 15-minute one above.
    escalation = analyze_escalation(store, cfg, now)
    recent = store.events_since(now - 3600, limit=200)

    # Briefing inputs. Physical feeds get a wider window than the wire: a
    # hurricane does not stop being one because nobody re-filed in the last hour.
    from . import media
    wire = store.wire_events(now - 6 * 3600, limit=300)
    for e in wire:
        # Only a cached thumbnail earns a key. The snapshot carries the key and
        # the source URL, never the image bytes — inlining a few hundred KB of
        # base64 into the sentinel contract to decorate a UI is not a trade.
        if e.get("image") and media.cache_path(media.key_for(e["image"]), cfg).exists():
            e["media_key"] = media.key_for(e["image"])
    physical = store.physical_events(now - 24 * 3600, limit=200)
    briefing = build_briefing(report, escalation, physical, wire, now)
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
        "escalation": escalation,
        "briefing": briefing,
        "coverage": report["coverage"],
        "top_events_1h": feed[:40],
        "map_points": map_points,
        "orbital": orbital,
        "consumer_notes": [
            "all numbers derive from this installation's persisted history",
            "forecasts with status != 'ok' carry no usable number by design",
            "posture.index is a relative dial, not an absolute danger measure",
            "escalation is a second axis: what kind of events, not how many —"
            " escalation.regions[].gdelt_attention_z is GDELT-only volume and is"
            " not posture.index",
            "escalation carries its own as_of: it is scored on hourly buckets,"
            " the rest of the report on 15-minute ones",
            "briefing is a rendering of the blocks above, not a new measurement:"
            " every sentence is a template chosen by the certainty fields those"
            " blocks already publish, and nothing in it is model-generated",
            "briefing.cards[].certainty is the field to gate on — OBSERVED is a"
            " sensor or agency report, MEASURED is a statistic with enough"
            " history behind it, PROVISIONAL means the arithmetic ran but the"
            " denominator, baseline or collection is too thin to lean on",
            "briefing.cards[].media_key names a thumbnail in the local cache and"
            " is resolved to bytes only when the dashboard is baked; the"
            " snapshot never carries image data",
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
