"""Snapshot publication — the contract with downstream consumers.

The sentinel layer reads this file and nothing else. Writes are atomic
(tmp + os.replace) so a reader never sees a half-written document, matching
the pattern AetherSense uses for presence.json.
"""

from __future__ import annotations

import hashlib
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
from . import workstation


# The plot layer's window and cap. Published in `map_coverage` so a surface can
# state what it is actually showing: a map that silently drops the rest of a busy
# window while its caption implies it holds everything is the same class of error
# as a stale reading presented as current.
MAP_WINDOW_H = 6
MAP_CAP = 500


def build(store: Store, cfg: Config = CONFIG, now: float | None = None,
          known_at: float | None = None) -> dict[str, Any]:
    """Assemble the published document.

    `known_at` is the as-of replay cutoff: every read below is restricted to
    rows ingested by then. It defaults to None, meaning the live path reads
    everything stored, and it is threaded into every store call rather than
    only the analyzer — a briefing card or a map point sourced from a row that
    had not arrived yet is the same lookahead error in a smaller costume.

    Callers wanting a replay should go through `replay.build_replayed_snapshot`,
    which gates on whether the corpus can support one first.
    """
    now = now or time.time()
    report = analyze(store, cfg, now, known_at)
    # Scored on its own hourly grid, so it carries its own as_of rather than
    # borrowing the 15-minute one above.
    escalation = analyze_escalation(store, cfg, now, known_at)
    recent = store.events_since(now - 3600, limit=200, known_at=known_at)

    # Briefing inputs. Physical feeds get a wider window than the wire: a
    # hurricane does not stop being one because nobody re-filed in the last hour.
    from . import media
    wire = store.wire_events(now - 6 * 3600, limit=300, known_at=known_at)
    for e in wire:
        # Only a cached thumbnail earns a key. The snapshot carries the key and
        # the source URL, never the image bytes — inlining a few hundred KB of
        # base64 into the sentinel contract to decorate a UI is not a trade.
        if e.get("image") and media.cache_path(media.key_for(e["image"]), cfg).exists():
            e["media_key"] = media.key_for(e["image"])
    physical = store.physical_events(now - 24 * 3600, limit=200,
                                     known_at=known_at)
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
    # `uid` and nothing else of the record: a point must be able to open its
    # evidence, but the title and url of 500 rows would roughly triple the
    # largest block in a document polled every 60 seconds. The identity travels;
    # the evidence is fetched when a point is actually opened.
    # `lat is not None` is what keeps publisher headlines off the map. It is not
    # incidental: no RSS row in the corpus carries a coordinate, because a wire
    # story names a region and never a site, and plotting a region centroid as a
    # precise position is the invented precision PLAN-interface.md:31 forbids.
    plotted = [
        {"uid": e["uid"], "lat": e["lat"], "lon": e["lon"],
         "severity": round(e["severity"], 3), "category": e["category"]}
        for e in sorted(store.events_since(now - MAP_WINDOW_H * 3600, limit=4000,
                                          known_at=known_at),
                        key=lambda e: e["severity"])
        if e["lat"] is not None and e["category"] != "orbital"
    ]
    map_points = plotted[-MAP_CAP:]

    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "map_coverage": {
            "window_hours": MAP_WINDOW_H,
            "cap": MAP_CAP,
            "plotted": len(map_points),
            # Coordinate-bearing rows the window held before the cap applied.
            "eligible": len(plotted),
        },
        "callsign": CALLSIGN,
        "producer": f"worldmonitor/{__version__}",
        "generated_at": now,
        "generated_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "as_of": report["as_of"],
        "as_of_note": report["as_of_note"],
        # Null on the live path. A number means the document is a replay: only
        # rows ingested by that instant were read. `replay` carries the rest.
        "known_at": known_at,
        "posture": report["posture"],
        "hotspots": report["hotspots"],
        "anomalies": report["anomalies"],
        "forecasts": report["forecasts"],
        "correlations": report["correlations"],
        "regions": report["regions"],
        "escalation": escalation,
        "briefing": briefing,
        "case_briefing": workstation.briefing(store, known_at, cfg.sentinel_briefing_tokens),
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
            "known_at is null on a live document and set on a replay, where"
            " every read was filtered on ingested <= known_at — what this"
            " installation had collected by then, not what happened by then",
            "a replay also carries a top-level `replay` block with the"
            " per-source feasibility that was checked before it was rendered;"
            " coverage.collectors stays live because collector health has no"
            " history to replay",
        ],
    }


def write(store: Store, cfg: Config = CONFIG, doc: dict | None = None) -> Path:
    """Publish the snapshot. `doc` lets a caller that already built one reuse it
    rather than paying for a second full analysis; the returned document is
    mutated in place with `case_delivery_id`, so a caller can pass it straight
    on to the bake."""
    if doc is None:
        doc = build(store, cfg)
    block=doc['case_briefing']
    dependencies=[eid for packet in block['packets'] for eid in packet['supporting_evidence']+packet['contrary_evidence']]
    prepared=workstation.append(store,'delivery',dict(state='prepared',consumer='sentinel',block=block),dependencies=dependencies)
    doc['case_delivery_id']=prepared['logical_id']
    cfg.ensure_dirs()
    target = cfg.snapshot_path
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, default=str))
    os.replace(tmp, target)
    # The confirmation carries a hash, not a second copy of the block: ws_records
    # has a no-delete trigger and is excluded from retention, so a full briefing
    # duplicated every tick is undeletable weight. The prepared record above holds
    # the content, and the two-phase pair stays intact — a failed os.replace still
    # leaves the delivery at `prepared`, which is how a failed write is detected.
    workstation.append(store,'delivery',dict(state='published',consumer='sentinel',
                       block_sha256=hashlib.sha256(json.dumps(block,sort_keys=True,default=str).encode()).hexdigest()),
                       logical_id=prepared['logical_id'],dependencies=dependencies+[prepared['id']])
    return target


def read(cfg: Config = CONFIG) -> dict[str, Any] | None:
    try:
        return json.loads(cfg.snapshot_path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
