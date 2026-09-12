"""Agent-sized digest — the sentinel contract, reduced to something a small
local model can actually hold.

`snapshot.json` is the contract, but it is ~40,000 tokens of which most is
display payload: map points, per-region tables, the hour's event feed. The
sentinel layer runs a 7B model on a 4 GB card with a 4,096-token window, so it
cannot read the contract it was designed for.

The reduction lives here, on the producer side, deliberately. A consumer that
reduces the tree itself has to re-derive the honesty rules, and the failure mode
is silent: a `weak` flag dropped, a PROVISIONAL statistic quoted as a finding,
`escalation.regions[].gdelt_attention_z` read as if it were `posture.index`.
Provenance travels with the number, through every layer, to the consumer — so
every caveat that qualifies a value here travels with it or the value is
dropped.

Nothing in this module measures anything. It selects from blocks the snapshot
already published, and `narrative.build_briefing` already did the work of
turning those into sentences a downstream reader can lift. Written atomically
next to the snapshot, same tmp + os.replace as `snapshot.write`.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from . import CALLSIGN, __version__
from .config import CONFIG, Config
from . import snapshot as snapshot_mod

DIGEST_SCHEMA_VERSION = 2

# The document this reducer knows how to read. A snapshot older than this
# predates `briefing`, and the digest degrades rather than inventing one.
MIN_SNAPSHOT_SCHEMA = 2

HOTSPOT_CAP = 3
NOTABLE_CAP = 5
ESCALATION_CAP = 3

# No single card kind may fill the notable list. Three named hurricanes are
# three OBSERVED facts and they sort to the top every time, which would leave a
# reader believing the weather was the whole of the world's last hour.
KIND_CAP = 2

# `tools._cap()` on the consumer truncates at 3,000 characters. Staying well
# under it means the caveats at the end of the rendering survive; a caveat cut
# off mid-sentence by someone else's truncation is a caveat that did not travel.
TEXT_CAP = 1800

# Past this, the reading is described as a last known state rather than as
# current, and anything in it that was only true at collection time is dropped.
STALE_AFTER_HOURS = 2

# Cards that duplicate a block the digest already carries in structured form.
# `verdict` restates posture; `limits` restates the caveats and warnings.
_SKIP_CARD_KINDS = frozenset({"verdict", "limits"})

# Preference order for the cards that do travel. Observed ground truth — an
# agency saying a hurricane exists — outranks a wire headline, which outranks a
# statistical anomaly that is usually PROVISIONAL arithmetic off a thin base.
_CARD_PRIORITY = {"ground_truth": 0, "headline": 1, "anomaly": 2}

_REGION_NAMES = {
    "N_AMERICA": "North America",
    "S_AMERICA": "South America",
    "MIDDLE_EAST": "Middle East",
    "S_ASIA": "South Asia",
    "E_ASIA": "East Asia",
    "SE_ASIA": "Southeast Asia",
    "C_ASIA": "Central Asia",
}


def _iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(ts))


def _region_label(region: str) -> str:
    return _REGION_NAMES.get(region, region.replace("_", " ").title())


def _clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _posture(snapshot: dict[str, Any]) -> dict[str, Any]:
    p = snapshot.get("posture") or {}
    return {
        "index": p.get("index"),
        "level": p.get("level"),
        # Both of these qualify the index and are never dropped: maturity says
        # whether the baselines behind it have settled, and the caveat says the
        # dial is relative to this installation rather than to a calm world.
        "learning_mode": bool(p.get("learning_mode")),
        "baseline_maturity": p.get("baseline_maturity"),
        "caveat": _clip(p.get("caveat") or "", 240),
    }


def _hotspots(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for h in (snapshot.get("hotspots") or [])[:HOTSPOT_CAP]:
        trend_ok = h.get("trend_status") == "ok"
        out.append(
            {
                "region": h.get("region"),
                "label": _region_label(h.get("region") or ""),
                "band": h.get("band"),
                "combined": h.get("combined"),
                # A trend the producer would not stand behind travels as null
                # plus its status, never as a number with the status stripped.
                "trend_24h": h.get("trend_24h") if trend_ok else None,
                "trend_status": h.get("trend_status"),
            }
        )
    return out


def _notable(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Briefing cards, reduced to headline plus the certainty that qualifies it.

    Only the headline travels. The body is several hundred words of explanation
    written for a human reading a dashboard, and the certainty label carries the
    part a model needs in order not to overstate the headline.
    """
    cards = (snapshot.get("briefing") or {}).get("cards") or []
    ranked = sorted(
        (c for c in cards if c.get("kind") not in _SKIP_CARD_KINDS),
        key=lambda c: (_CARD_PRIORITY.get(c.get("kind", ""), 9), c.get("id", "")),
    )
    out: list[dict[str, Any]] = []
    per_kind: dict[str, int] = {}
    for c in ranked:
        kind = c.get("kind") or ""
        if per_kind.get(kind, 0) >= KIND_CAP:
            continue
        per_kind[kind] = per_kind.get(kind, 0) + 1
        out.append(
            {
                "kind": kind,
                "certainty": c.get("certainty"),
                "region": c.get("region"),
                "headline": _clip(c.get("headline") or "", 150),
            }
        )
        if len(out) >= NOTABLE_CAP:
            break
    return out


def _escalation(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """The second axis: what kind of events, not how many.

    `gdelt_attention_z` is deliberately not carried. It is GDELT-only volume,
    the snapshot's own consumer_notes warn against reading it as posture, and a
    number that is only safe to read alongside a warning is not safe to put in
    front of a 7B model.
    """
    regions = (snapshot.get("escalation") or {}).get("regions") or []
    scored = [r for r in regions if r.get("escalation_z") is not None]
    scored.sort(key=lambda r: -(r.get("escalation_z") or 0))
    return [
        {
            "region": r.get("region"),
            "label": _region_label(r.get("region") or ""),
            "escalation_z": r.get("escalation_z"),
            "quadrant": r.get("quadrant"),
            "thin": bool(r.get("weak")) or bool(r.get("structurally_thin")) or r.get("status") != "ok",
            "weak": bool(r.get("weak")),
            "status": r.get("status"),
        }
        for r in scored[:ESCALATION_CAP]
    ]


def _data_age_hours(snapshot: dict[str, Any], now: float) -> float | None:
    """Age of the reading itself, measured from the last complete scoring
    bucket rather than from when this file was written. The reduction is cheap
    and can be re-run at any time, so a fresh digest says nothing about fresh
    data."""
    as_of = snapshot.get("as_of")
    if not isinstance(as_of, (int, float)):
        return None
    return (now - as_of) / 3600.0


def _warnings(snapshot: dict[str, Any], now: float) -> list[str]:
    """Everything that should stop a reader leaning on the numbers above."""
    warnings: list[str] = []
    posture = snapshot.get("posture") or {}
    coverage = snapshot.get("coverage") or {}

    # Nothing polls unless someone starts it, so a document that reports its own
    # write time while staying silent about the age of what it describes is the
    # exact failure this contract is meant to avoid. The consumer computes age
    # from as_of too; saying it here means the warning survives a consumer that
    # forgets to.
    age_h = _data_age_hours(snapshot, now)
    if age_h is not None and age_h >= STALE_AFTER_HOURS:
        age = f"{age_h:.0f}h" if age_h < 48 else f"{age_h / 24:.0f} days"
        warnings.append(
            f"this reading is {age} old — nothing newer has been collected, so treat it "
            f"as the last known state, not as current"
        )

    if posture.get("learning_mode"):
        warnings.append(
            "baselines are still settling (learning_mode): scores are served but "
            "alerting on them is not advised"
        )
    if coverage.get("collectors_are_live") is False:
        warnings.append("collectors are not currently running; this is the last state collected")
    if coverage.get("forecast_ready") is False:
        warnings.append("not enough history for forecasts")

    failing = [
        c.get("name")
        for c in (coverage.get("collectors") or [])
        if c.get("last_error")
    ]
    if failing:
        warnings.append("collectors reporting errors: " + ", ".join(str(f) for f in failing))

    span = coverage.get("history_span_hours")
    if isinstance(span, (int, float)) and span < 48:
        amount = "under an hour" if span < 1 else f"only {span:.0f}h"
        warnings.append(
            f"{amount} of history behind these baselines; deviation is weakly grounded"
        )
    if snapshot.get("known_at") is not None:
        warnings.append(
            "this is a replay: only rows ingested by known_at were read, which is what this "
            "installation had collected by then, not what had happened by then"
        )
    return warnings


def render_text(digest: dict[str, Any]) -> str:
    """A rendering the consumer can lift verbatim into a prompt.

    Selection and phrasing only — every value here was published by the
    snapshot, and the sentences are templates, not generation.

    If the result runs past the cap it is re-rendered with fewer notable items
    rather than truncated. The caveats sit at the end, and a document cut off
    by length loses exactly the part that qualifies everything above it.
    """
    for limit in range(len(digest.get("notable") or []), -1, -1):
        text = _render(digest, limit)
        if len(text) <= TEXT_CAP:
            return text
    # Drop complete measurement blocks before sacrificing their qualifications.
    reduced = dict(digest, notable=[])
    for block in ("hotspots", "escalation", "posture"):
        reduced[block] = {} if block == "posture" else []
        text = _render(reduced, 0)
        if len(text) <= TEXT_CAP:
            return text
    # Arbitrarily long upstream warnings cannot all fit. Withhold measurements
    # and explicitly direct the consumer to the complete structured warnings.
    return (
        "AETHERWATCH: measurements withheld from this text because their complete "
        "qualifications exceed the text budget. Read the structured digest warnings "
        "and freshness fields before using any values. No current conclusion is "
        "provided by this text. OBSERVED = reported; MEASURED = a statistic; "
        "PROVISIONAL = insufficient baseline support."
    )


def _render(digest: dict[str, Any], notable_limit: int) -> str:
    lines: list[str] = []
    p = digest["posture"]

    head = f"{digest['callsign']} world state as of {digest.get('as_of_iso') or 'unknown'}."
    lines.append(head)

    if p.get("index") is not None:
        maturity = " (baselines still settling)" if p.get("learning_mode") else ""
        lines.append(
            f"Global posture: {p.get('level')} at {p.get('index')} on a 0-100 dial{maturity}."
        )
        lines.append(f"What that dial means: {p['caveat']}")

    if digest["hotspots"]:
        lines.append("")
        lines.append("Most active regions:")
        for h in digest["hotspots"]:
            trend = (
                f", 24h trend {h['trend_24h']:+.1f}"
                if isinstance(h.get("trend_24h"), (int, float))
                else ", 24h trend not established"
            )
            lines.append(f"- {h['label']}: {h['band']} ({h['combined']}){trend}")

    notable = digest["notable"][:notable_limit]
    if notable:
        lines.append("")
        lines.append("Notable, each tagged with how well it is established:")
        for n in notable:
            region = f"[{_region_label(n['region'])}] " if n.get("region") else ""
            lines.append(f"- {n['certainty']}: {region}{n['headline']}")

    if digest["escalation"]:
        lines.append("")
        lines.append(
            "Escalation axis (the character of events, not their volume; separate from posture):"
        )
        for e in digest["escalation"]:
            thin = " — thin data, read as a hint only" if e["thin"] else ""
            lines.append(f"- {e['label']}: {e['quadrant']} (z {e['escalation_z']}){thin}")

    if digest["warnings"]:
        lines.append("")
        lines.append("Caveats:")
        for w in digest["warnings"]:
            lines.append(f"- {w}")

    lines.append("")
    lines.append(
        "OBSERVED = an instrument or agency reported it. MEASURED = a statistic with enough "
        "history behind it. PROVISIONAL = the arithmetic ran but the baseline is too thin to "
        "lean on. Every number above is relative to this installation's own collected history."
    )
    return "\n".join(lines)


def build(snapshot: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """Reduce a published snapshot to the agent-sized document. Pure; no I/O."""
    now = now or time.time()
    schema = snapshot.get("schema_version") or 0
    age_h = _data_age_hours(snapshot, now)
    _stale = age_h is not None and age_h >= STALE_AFTER_HOURS

    digest: dict[str, Any] = {
        "digest_schema_version": DIGEST_SCHEMA_VERSION,
        "snapshot_schema_version": schema,
        "callsign": snapshot.get("callsign") or CALLSIGN,
        "producer": snapshot.get("producer") or f"worldmonitor/{__version__}",
        "generated_at": now,
        "generated_at_iso": _iso(now),
        # The age that matters is the data's, not this file's. A digest rebuilt
        # today from a five-day-old snapshot is a five-day-old reading, and
        # `as_of` is what the consumer must compute staleness from.
        "as_of": snapshot.get("as_of"),
        "as_of_iso": _iso(snapshot.get("as_of")),
        "as_of_note": snapshot.get("as_of_note"),
        "snapshot_generated_at_iso": snapshot.get("generated_at_iso"),
        "known_at": snapshot.get("known_at"),
        "posture": _posture(snapshot),
        "hotspots": _hotspots(snapshot),
        "notable": _notable(snapshot) if schema >= 3 else [],
        "escalation": _escalation(snapshot) if schema >= 2 else [],
        "coverage": {
            "events_total": (snapshot.get("coverage") or {}).get("events_total"),
            "history_span_hours": (snapshot.get("coverage") or {}).get("history_span_hours"),
            # Collector health was recorded when the snapshot was built. On an
            # old document it describes the past, and a stale `true` here reads
            # as "collecting right now" to anyone who does not check the date.
            "collectors_are_live": (
                (snapshot.get("coverage") or {}).get("collectors_are_live")
                if not _stale else None
            ),
        },
        "warnings": _warnings(snapshot, now),
        "case_briefing": snapshot.get("case_briefing"),
        "case_delivery_id": snapshot.get("case_delivery_id"),
    }

    if schema < MIN_SNAPSHOT_SCHEMA:
        digest["warnings"].insert(
            0,
            f"snapshot schema {schema} predates this digest (expects >= {MIN_SNAPSHOT_SCHEMA});"
            " some blocks are omitted rather than guessed",
        )
    digest["text"] = render_text(digest)
    return digest


def write(cfg: Config = CONFIG, doc: dict[str, Any] | None = None,
          now: float | None = None) -> Path | None:
    """Publish the digest beside the snapshot. Returns None if there is no
    snapshot to reduce — the caller decides whether that is fatal."""
    doc = doc if doc is not None else snapshot_mod.read(cfg)
    if doc is None:
        return None
    cfg.ensure_dirs()
    target = cfg.digest_path
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(build(doc, now), indent=2, default=str), encoding="utf-8")
    os.replace(tmp, target)
    return target


def read(cfg: Config = CONFIG) -> dict[str, Any] | None:
    try:
        return json.loads(cfg.digest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
