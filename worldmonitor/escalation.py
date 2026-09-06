"""The escalation axis: what kind of events, not how many of them.

Everything in analyzer.py scores volume deviation, and volume cannot separate
more coverage from worse events. GDELT is a media-density feed — a region can
double its event count because a wire service woke up.

QuadClass gives a second axis that volume cannot express. Two questions that
are genuinely independent of each other:

  material_share      what fraction of a region's events are material conflict
                      (CAMEO QuadClass 4) rather than talk about conflict
  goldstein_material  how severe those material events are, on CAMEO's
                      -10..+10 scale, conditioned on quad == 4

Averaging Goldstein over *all* rows would largely restate material_share, since
quad=4 rows carry systematically negative Goldstein. Conditioning it on quad=4
keeps the two axes separate, so blending them is not double-counting.

A region whose volume is flat while its mix rotates verbal -> material is
escalating, and the posture index in analyzer.py cannot see it.

Caveats that ship with the numbers rather than living in a design doc:

  - Absolute material_share here is NOT the world's material-conflict rate.
    collectors/gdelt.py drops low-mention diplomacy/cooperation rows at ingest,
    so cooperative chatter is under-represented by construction. The filter is
    constant across every tick, so deviation over time stays valid; the level
    does not.
  - `category` is derived from the CAMEO root code and QuadClass comes from the
    same taxonomy, so scoring escalation *within* a category would be partly
    tautological. Regions are scored across all categories.
  - Both axes read GDELT rows only, so the share is immune to another collector
    being added. The volume axis is not, which is why it is named
    `gdelt_attention_z` and not `attention` — `posture` in the same snapshot is
    all-source and the two must never be read as the same measurement.
  - The poller misses a GDELT 15-minute slice whenever a run lands after the
    next export has already replaced lastupdate.txt. Observed live: hours with
    4, 3 and 1 slices inside the same day. A short bucket is a collection gap,
    not a quiet region, so the volume axis only reads fully-collected buckets.
    The mix ratio is unaffected — a slice's composition does not depend on how
    many other slices arrived — so it uses every bucket with a real denominator.
"""

from __future__ import annotations

import math
import time
from typing import Any

from .config import CONFIG, Config
from .store import Store

# A proportion needs a denominator. Per-region 15-minute slices are too thin for
# one — most regions see single-digit events — so escalation works in hourly
# buckets while the rest of the analyzer stays on the 15-minute grid.
BUCKET_S = 3600

# Below this many events in a bucket, a share is noise dressed as a ratio.
MIN_BUCKET_EVENTS = 40
# Goldstein is only reported when enough material events back it.
MIN_MATERIAL_EVENTS = 5
# Fewer usable baseline buckets than this and the region reports no number.
MIN_BASELINE_BUCKETS = 12
# A bucket whose rows are not fully populated with CAMEO columns is dropped
# rather than averaged over: a partial backfill would deflate historical shares
# and manufacture an escalation that never happened.
MIN_QUAD_COVERAGE = 0.98

# GDELT publishes an export every 15 minutes, so a fully collected hour holds
# this many distinct slice stamps. Derived, not hardcoded, so changing the
# poll cadence cannot silently invalidate the volume axis.
def _expected_slices(cfg: Config) -> int:
    interval = cfg.collector_intervals_s.get("gdelt", 900)
    return max(1, BUCKET_S // max(interval, 1))


# Blend weights, disclosed in the output.
W_SHARE = 0.65
W_GOLDSTEIN = 0.35

Z_HIGH = 1.0

# Unlocated GDELT rows all land in GLOBAL, so it is a bucket of leftovers rather
# than a place. Scoring it would dominate every ranking with nothing.
_EXCLUDED_REGIONS = {"GLOBAL"}


def _mean_std(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    if len(values) < 2:
        return mean, 0.0
    var = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return mean, math.sqrt(var)


def _share_denominator(std: float, share: float, n: int) -> float:
    """Never divide a proportion by a std of zero.

    The floor is the binomial standard error at the current denominator, which
    is the smallest deviation that could still be sampling noise.
    """
    se = math.sqrt(max(share * (1.0 - share), 1e-6) / max(n, 1))
    return max(std, se, 1e-6)


def _quadrant(escalation_z: float, attention_z: float | None) -> str:
    """Name the cell. Without a usable volume reading, only the axis we have.

    Returning "escalating_quietly" on a missing attention_z would assert the
    region is quiet when the truth is that we failed to collect it.
    """
    hot = escalation_z >= Z_HIGH
    if attention_z is None:
        return "escalating_attention_unknown" if hot else "nominal_attention_unknown"
    loud = attention_z >= Z_HIGH
    if hot and loud:
        return "crisis"
    if hot:
        # The cell the volume model structurally cannot reach.
        return "escalating_quietly"
    if loud:
        return "media_storm"
    return "nominal"


def analyze_escalation(store: Store | None = None, cfg: Config = CONFIG,
                       now: float | None = None,
                       known_at: float | None = None) -> dict[str, Any]:
    """Score every region on mix rotation and material severity.

    `known_at` is the as-of replay cutoff and filters on `ingested`. It matters
    more here than anywhere else in the codebase: both axes read GDELT only, and
    GDELT is the source whose history arrives in one backfilled block, so a
    replay behind that block would read a collection gap as de-escalation.
    """
    store = store or Store(cfg)
    now = now or time.time()

    # Same anchoring rule as the rest of the analyzer: the bucket containing
    # `now` is still filling and would read as a lull on every run.
    end = (now // BUCKET_S * BUCKET_S) - BUCKET_S
    start = end - cfg.baseline_hours * 3600
    edges = list(range(int(start), int(end) + BUCKET_S, BUCKET_S))
    index = {b: i for i, b in enumerate(edges)}

    expected_slices = _expected_slices(cfg)
    # Collection completeness is a property of the hour, not of a region.
    slice_coverage = store.gdelt_slice_coverage(start, BUCKET_S, known_at)
    complete_buckets = {b for b, n in slice_coverage.items()
                        if n >= expected_slices}
    short_buckets = sum(1 for b in edges
                        if slice_coverage.get(b, 0) < expected_slices)

    per_region: dict[str, list[dict | None]] = {}
    dropped_uncovered = 0
    for bucket, region, _slices, n_total, n_quad, n_material, gold, tone in \
            store.quad_buckets(start, BUCKET_S, known_at):
        if bucket not in index or region in _EXCLUDED_REGIONS:
            continue
        n_total = int(n_total or 0)
        n_quad = int(n_quad or 0)
        if not n_total:
            continue
        if n_quad / n_total < MIN_QUAD_COVERAGE:
            dropped_uncovered += 1
            continue
        slots = per_region.setdefault(region, [None] * len(edges))
        slots[index[bucket]] = {
            "n": n_total,
            "material": int(n_material or 0),
            "goldstein": gold,
            "tone": tone,
            "complete": bucket in complete_buckets,
        }

    regions: list[dict[str, Any]] = []
    for region, slots in per_region.items():
        current, baseline = slots[-1], slots[:-1]
        n_current = current["n"] if current else 0

        # Volume deviation, computed the way analyzer.py does it so the two are
        # comparable in shape — but only over fully collected buckets, on both
        # sides. Comparing a 4-slice hour against a baseline containing 1-slice
        # hours reports a collection gap as a surge.
        complete_counts = [float(b["n"]) for b in baseline
                           if b and b["complete"]]
        count_mean, count_std = _mean_std(complete_counts)
        if current and current["complete"] and len(complete_counts) >= 2:
            count_denom = count_std if count_std > 1e-6 else max(
                1.0, math.sqrt(max(count_mean, 1.0)))
            attention_z = (n_current - count_mean) / count_denom
            attention_note = None
        else:
            attention_z = None
            attention_note = (
                f"current hour collected {slice_coverage.get(int(edges[-1]), 0)}"
                f"/{expected_slices} GDELT slices — collection gap,"
                " not a volume reading"
                if current and not current["complete"] else
                "not enough fully collected baseline hours")

        # The mix ratio does not care how many slices arrived, only that the
        # denominator is big enough to be a ratio at all.
        usable = [b for b in baseline if b and b["n"] >= MIN_BUCKET_EVENTS]
        entry: dict[str, Any] = {
            "region": region,
            "events_current": n_current,
            "hour_slices_collected": slice_coverage.get(int(edges[-1]), 0),
            "hour_slices_expected": expected_slices,
            "events_baseline_mean_complete_hours": round(count_mean, 2),
            "gdelt_attention_z": (round(attention_z, 2)
                                  if attention_z is not None else None),
            "gdelt_attention_note": attention_note,
            "baseline_buckets": len(usable),
            # How often this region can be scored at all. A region that clears
            # the floor in a minority of hours is structurally thin, which is a
            # property of the region, not news about this hour.
            "baseline_coverage": round(len(usable) / max(len(baseline), 1), 2),
            "structurally_thin": len(usable) < 0.5 * max(len(baseline), 1),
        }

        if current is None or n_current < MIN_BUCKET_EVENTS:
            entry.update(status="insufficient_volume", quadrant=None,
                         escalation_z=None,
                         note=f"current bucket has {n_current} events,"
                              f" below the {MIN_BUCKET_EVENTS} needed for a share")
            regions.append(entry)
            continue
        if len(usable) < MIN_BASELINE_BUCKETS:
            entry.update(status="insufficient_history", quadrant=None,
                         escalation_z=None,
                         note=f"{len(usable)} usable baseline buckets,"
                              f" need {MIN_BASELINE_BUCKETS}")
            regions.append(entry)
            continue

        share_current = current["material"] / n_current
        shares = [b["material"] / b["n"] for b in usable]
        share_mean, share_std = _mean_std(shares)
        share_z = (share_current - share_mean) / _share_denominator(
            share_std, share_mean, n_current)

        entry.update({
            "status": "ok",
            "material_events_current": current["material"],
            "material_share": round(share_current, 4),
            "material_share_baseline": round(share_mean, 4),
            "share_z": round(share_z, 2),
        })

        # Severity of the material events, independent of how many there are.
        gold_current = current["goldstein"]
        gold_base = [b["goldstein"] for b in usable
                     if b["goldstein"] is not None
                     and b["material"] >= MIN_MATERIAL_EVENTS]
        if (gold_current is not None
                and current["material"] >= MIN_MATERIAL_EVENTS
                and len(gold_base) >= MIN_BASELINE_BUCKETS):
            gold_mean, gold_std = _mean_std(gold_base)
            gold_denom = gold_std if gold_std > 1e-6 else 1.0
            # Goldstein runs negative for conflict, so a drop is escalation.
            gold_z = (gold_mean - gold_current) / gold_denom
            escalation_z = W_SHARE * share_z + W_GOLDSTEIN * gold_z
            entry.update({
                "goldstein_material": round(gold_current, 3),
                "goldstein_material_baseline": round(gold_mean, 3),
                "goldstein_z": round(gold_z, 2),
                "escalation_basis": "material_share + goldstein_material",
            })
        else:
            gold_z = None
            escalation_z = share_z
            entry.update({
                "goldstein_material": (round(gold_current, 3)
                                       if gold_current is not None else None),
                "goldstein_z": None,
                "escalation_basis": "material_share only"
                                    " (too few material events for goldstein)",
            })

        entry["escalation_z"] = round(escalation_z, 2)
        entry["quadrant"] = _quadrant(escalation_z, attention_z)
        # A single hour over a thin baseline can produce a large z that means
        # nothing. Flag it rather than promoting it to a finding.
        entry["weak"] = (n_current < 2 * MIN_BUCKET_EVENTS
                         or len(usable) < 2 * MIN_BASELINE_BUCKETS)
        regions.append(entry)

    regions.sort(key=lambda r: (r["escalation_z"] is None,
                                -(r["escalation_z"] or 0.0)))
    scored = [r for r in regions if r["status"] == "ok"]

    return {
        "as_of": float(end + BUCKET_S),
        "as_of_note": "anchored to the last complete hour, not the in-flight one",
        "bucket_seconds": BUCKET_S,
        "baseline_hours": cfg.baseline_hours,
        "method": (f"material_share = quad4/all within GDELT rows;"
                   f" goldstein conditioned on quad=4;"
                   f" escalation_z = {W_SHARE}*share_z + {W_GOLDSTEIN}*goldstein_z"),
        "weights": {"material_share": W_SHARE, "goldstein_material": W_GOLDSTEIN},
        # Null live; set on a replay, where every read was filtered on
        # ingested <= known_at. Distinct from `as_of`, which is the last
        # complete hourly bucket this scoring anchored to.
        "known_at": known_at,
        "thresholds": {
            "z_high": Z_HIGH,
            "min_bucket_events": MIN_BUCKET_EVENTS,
            "min_material_events": MIN_MATERIAL_EVENTS,
            "min_baseline_buckets": MIN_BASELINE_BUCKETS,
            "min_quad_coverage": MIN_QUAD_COVERAGE,
        },
        "coverage": {
            "regions_scored": len(scored),
            "regions_seen": len(regions),
            "expected_slices_per_bucket": expected_slices,
            "hours_short_of_slices": short_buckets,
            "hours_in_window": len(edges),
            "region_buckets_dropped_uncovered": dropped_uncovered,
            "cameo_columns": store.cameo_coverage(known_at),
        },
        "regions": regions,
        "notes": [
            "material_share is a ratio inside GDELT, so adding another collector"
            " cannot move it; gdelt_attention_z is a volume metric and can",
            "absolute share is depressed by the ingest-side filter on low-mention"
            " diplomacy rows — read deviation, not level",
            "gdelt_attention_z is GDELT-only and is not posture.index",
            "regions marked weak have a thin denominator or a thin baseline",
            "structurally_thin regions clear the event floor in a minority of"
            " hours — for them `weak` is the normal state, not a finding",
            "gdelt_attention_z is null when the hour was not fully collected —"
            " a missed 15-minute slice is not a quiet region",
            "the volume baseline is a flat 48h window, so gdelt_attention_z"
            " still carries GDELT's hour-of-day cycle; hour-of-day baselining"
            " needs more history than the current GDELT span",
        ],
    }
