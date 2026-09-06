"""Baselines, anomaly scoring and short-horizon forecasting.

Everything here reads persisted history — never a live poll — so a forecast is
reproducible from the database alone. Where history is too thin to support a
number, the analyzer says so instead of inventing one. Downstream consumers
(the sentinel layer) must trust these fields, so no value is ever fabricated.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, asdict
from typing import Any

from .config import CONFIG, Config
from .priors import PRIOR_WEIGHT, band, prior_for
from .store import Store

# Category weights for the posture index: how much a unit of activity in this
# category moves the global needle.
_CATEGORY_WEIGHT = {
    "conflict": 1.00,
    "protest": 0.65,
    "space_weather": 0.55,
    "seismic": 0.50,
    "volcano": 0.50,
    "storm": 0.45,
    "flood": 0.45,
    "wildfire": 0.40,
    "hazard": 0.30,
    "headline": 0.35,
    # Market/prediction severity is a probability, not a threat level, so it
    # is weighted low and never drives posture on its own.
    "market": 0.15,
    "diplomacy": 0.20,
    "cooperation": -0.15,   # de-escalatory signal
    "orbital": 0.0,
}

@dataclass
class Series:
    """One (region, category) time series over the baseline window."""

    region: str
    category: str
    counts: list[int]
    severities: list[float]

    @property
    def observed(self) -> int:
        return sum(1 for c in self.counts if c > 0)

    def stats(self) -> tuple[float, float]:
        """Mean and stdev of the baseline (all buckets except the last)."""
        base = self.counts[:-1]
        if not base:
            return 0.0, 0.0
        mean = sum(base) / len(base)
        if len(base) < 2:
            return mean, 0.0
        var = sum((c - mean) ** 2 for c in base) / (len(base) - 1)
        return mean, math.sqrt(var)


def _ewma(values: list[int], alpha: float = 0.35) -> float:
    if not values:
        return 0.0
    acc = float(values[0])
    for v in values[1:]:
        acc = alpha * v + (1 - alpha) * acc
    return acc


def build_series(store: Store, cfg: Config, now: float,
                 known_at: float | None = None) -> tuple[dict, list[int]]:
    """Assemble dense per-(region, category) series over the baseline window.

    `known_at` restricts the read to rows ingested by that instant — the as-of
    replay path. It is not the same thing as `now`: `now` chooses which buckets
    to score, `known_at` chooses which rows were knowable. Passing only `now`
    recomputes the past with today's knowledge, which is the lookahead bias
    `replay.py` exists to prevent.
    """
    bucket_s = cfg.bucket_minutes * 60
    window_s = cfg.baseline_hours * 3600
    # The bucket containing `now` is still filling; including it would read as
    # a spurious lull on every run. Anchor everything to the last complete one.
    end = (now // bucket_s * bucket_s) - bucket_s
    start = (end - window_s) // bucket_s * bucket_s
    edges = list(range(int(start), int(end) + bucket_s, bucket_s))
    index = {b: i for i, b in enumerate(edges)}

    series: dict[tuple[str, str], Series] = {}
    for bucket, region, category, count, mean_sev in store.bucket_counts(
            start, bucket_s, known_at):
        if bucket not in index:
            continue
        key = (region, category)
        s = series.get(key)
        if s is None:
            s = Series(region, category, [0] * len(edges), [0.0] * len(edges))
            series[key] = s
        i = index[bucket]
        s.counts[i] = count
        s.severities[i] = float(mean_sev or 0.0)
    return series, edges


def analyze(store: Store | None = None, cfg: Config = CONFIG,
            now: float | None = None,
            known_at: float | None = None) -> dict[str, Any]:
    store = store or Store(cfg)
    now = now or time.time()
    bucket_s = cfg.bucket_minutes * 60
    series, edges = build_series(store, cfg, now, known_at)
    # Two different quantities, and conflating them was reporting window length
    # as confidence — the standing rule this project keeps re-learning.
    # `buckets_in_window` is the size of the grid, fixed by the window
    # arithmetic; it is 193 for a 48h/15min window whether the database holds
    # 69,000 events or none. `buckets_populated` is how many of them anything
    # actually landed in. Maturity must key on the second.
    buckets_in_window = len(edges)
    buckets_populated = len(
        {i for s in series.values() for i, c in enumerate(s.counts) if c}
    )
    as_of = float(edges[-1] + cfg.bucket_minutes * 60) if edges else now

    anomalies: list[dict] = []
    forecasts: list[dict] = []
    region_roll: dict[str, dict[str, Any]] = {}

    for (region, category), s in series.items():
        mean, std = s.stats()
        current = s.counts[-1] if s.counts else 0
        # A count series' floor noise is Poisson; never divide by a std of 0.
        denom = std if std > 1e-6 else max(1.0, math.sqrt(max(mean, 1.0)))
        z = (current - mean) / denom
        recent_sev = max(s.severities[-4:] or [0.0])

        rr = region_roll.setdefault(
            region,
            {"events_window": 0, "z_max": 0.0, "z_category": None,
             "severity_peak": 0.0, "categories": {}},
        )
        rr["events_window"] += sum(s.counts)
        rr["categories"][category] = {
            "count_window": sum(s.counts),
            "count_current_bucket": current,
            "baseline_mean": round(mean, 3),
            "baseline_std": round(std, 3),
            "z": round(z, 2),
            "severity_recent": round(recent_sev, 3),
        }
        if z > rr["z_max"]:
            rr["z_max"] = round(z, 2)
            rr["z_category"] = category
        rr["severity_peak"] = round(max(rr["severity_peak"], recent_sev), 3)

        if abs(z) >= 2.0 and sum(s.counts) >= 3:
            conf = _baseline_confidence(s.observed, mean, std, cfg)
            anomalies.append({
                "region": region,
                "category": category,
                "z": round(z, 2),
                "direction": "spike" if z > 0 else "lull",
                "current": current,
                "baseline_mean": round(mean, 3),
                "baseline_std": round(std, 3),
                "samples": s.observed,
                "severity_recent": round(recent_sev, 3),
                "baseline_confidence": round(conf, 3),
                # A single event against a near-zero baseline is arithmetically
                # a huge z-score and epistemically nothing. Say so.
                # A spike of one event over a near-zero baseline is
                # arithmetically huge and epistemically nothing. A lull is
                # not weak for the same reason, so only spikes get the test.
                "weak": bool(conf < 0.20 or (z > 0 and current < 3)),
                "note": "baseline_confidence rates the baseline, not a prediction",
            })

        forecasts.append(_forecast(s, mean, std, cfg, bucket_s))

    # Rank by deviation tempered by how much the baseline is worth trusting.
    anomalies.sort(key=lambda a: -(abs(a["z"]) * (0.25 + a["baseline_confidence"])))
    forecasts = [f for f in forecasts if f["status"] == "ok"]
    forecasts.sort(key=lambda f: -f["expected"])

    posture, region_scores = _posture(series, region_roll, buckets_populated, cfg, edges)
    for region, detail in region_scores.items():
        region_roll.setdefault(region, {}).update(detail)
    coverage = _coverage(store, buckets_in_window, buckets_populated, edges, cfg,
                         known_at)

    hotspots = [
        {"region": region, **{k: v for k, v in detail.items() if k != "categories"}}
        for region, detail in region_roll.items()
        if region not in ("GLOBAL", "OCEAN", "POLAR")
    ]
    hotspots.sort(key=lambda d: -d.get("combined", 0.0))
    hotspots = hotspots[:8]

    return {
        "generated_at": now,
        "as_of": as_of,
        "as_of_note": "analysis anchored to the last complete bucket, not the "
                      "in-flight one",
        # Distinct from `as_of`, which is the bucket the scoring anchors to.
        # `known_at` is the knowledge cutoff: null means every stored row was
        # eligible, a number means only rows ingested by then were read.
        "known_at": known_at,
        "window_hours": cfg.baseline_hours,
        "bucket_minutes": cfg.bucket_minutes,
        "posture": posture,
        "hotspots": hotspots,
        "anomalies": anomalies[:25],
        "forecasts": forecasts[:25],
        "correlations": _correlations(series, cfg),
        "regions": region_roll,
        "coverage": coverage,
    }


def _baseline_confidence(samples: int, mean: float, std: float,
                         cfg: Config) -> float:
    """How much the *baseline* is worth trusting: more samples, less dispersion.

    This is not forecast skill. It says nothing about whether a prediction is
    any good — only whether the mean and sigma it deviates from are meaningful.
    """
    if samples <= 1:
        return 0.0
    sample_term = samples / (samples + cfg.min_buckets_for_forecast)
    cv = (std / mean) if mean > 0 else 2.0
    dispersion_term = 1.0 / (1.0 + max(0.0, cv - 1.0))
    return max(0.0, min(1.0, sample_term * dispersion_term))


def _backtest(counts: list[int], k: int = 24) -> dict:
    """Walk-forward one-step-ahead check of the same EWMA used to forecast.

    Predicts each of the last k buckets from only the buckets before it and
    compares against a naive "predict the running mean" baseline. Without this
    the confidence field would report how long we have been collecting, which
    says nothing about whether the forecast works.
    """
    n = len(counts)
    start = max(2, n - k)
    err = naive_err = 0.0
    actual_total = 0.0
    steps = 0
    for i in range(start, n):
        history = counts[:i]
        pred = _ewma(history)
        naive = sum(history) / len(history)
        actual = counts[i]
        err += abs(pred - actual)
        naive_err += abs(naive - actual)
        actual_total += actual
        steps += 1
    if steps == 0:
        return {"steps": 0, "mae": None, "nmae": None, "skill_vs_naive": None}
    mae = err / steps
    scale = (actual_total / steps) + 1.0
    return {
        "steps": steps,
        "mae": round(mae, 2),
        "nmae": round(mae / scale, 3),
        "skill_vs_naive": (round(1.0 - err / naive_err, 3)
                           if naive_err > 0 else None),
    }


def _forecast(s: Series, mean: float, std: float, cfg: Config,
              bucket_s: int) -> dict:
    """Next-bucket expectation. Honest about thin history."""
    base = {
        "region": s.region,
        "category": s.category,
        "horizon_minutes": cfg.bucket_minutes,
        "samples": s.observed,
    }
    if s.observed < cfg.min_buckets_for_forecast:
        return {
            **base,
            "status": "insufficient_history",
            "needed_samples": cfg.min_buckets_for_forecast,
            "expected": None,
            "interval": None,
            "confidence": 0.0,
            "backtest": None,
            "note": "not enough populated buckets to support a forecast",
        }
    expected = _ewma(s.counts)
    # Poisson-ish 80% interval, widened by observed overdispersion.
    spread = max(math.sqrt(max(expected, 0.0)), std)
    lo = max(0.0, expected - 1.28 * spread)
    hi = expected + 1.28 * spread
    trend = _ewma(s.counts[-4:]) - _ewma(s.counts[-12:-4] or s.counts[:-4])
    bt = _backtest(s.counts)
    # Confidence is measured accuracy, tempered by how much history backs it.
    accuracy = max(0.0, 1.0 - (bt["nmae"] if bt["nmae"] is not None else 1.0))
    depth = s.observed / (s.observed + cfg.min_buckets_for_forecast)
    confidence = max(0.0, min(1.0, accuracy * depth))
    return {
        **base,
        "status": "ok",
        "method": "ewma(0.35) + poisson interval",
        "expected": round(expected, 2),
        "interval": [round(lo, 2), round(hi, 2)],
        "trend": round(trend, 2),
        "direction": "rising" if trend > 0.5 else "falling" if trend < -0.5 else "flat",
        "confidence": round(confidence, 3),
        "confidence_basis": "walk-forward one-step-ahead accuracy x history depth",
        "history_depth": round(depth, 3),
        "backtest": bt,
    }


def _series_score(s: Series, idx: int, span: int) -> tuple[float, float, float, float]:
    """(deviation term, presence term, z, peak severity) for one series at idx."""
    lo = max(0, idx - span + 1)
    window = s.counts[lo: idx + 1]
    base = s.counts[:lo]
    recent = sum(window)
    mean = (sum(base) / len(base)) if base else 0.0
    if len(base) > 1:
        var = sum((c - mean) ** 2 for c in base) / (len(base) - 1)
        std = math.sqrt(var)
    else:
        std = 0.0
    denom = std if std > 1e-6 else max(1.0, math.sqrt(max(mean, 1.0)))
    rate = recent / max(1, len(window))
    z = (rate - mean) / denom
    sev = max(s.severities[lo: idx + 1] or [0.0])
    weight = _CATEGORY_WEIGHT.get(s.category, 0.3)
    if weight == 0.0:
        return 0.0, 0.0, z, sev
    quality = 0.4 + 0.6 * sev
    deviation = weight * max(-1.0, min(2.0, z / 3.0)) * quality
    presence = weight * sev * min(1.0, math.log1p(recent) / math.log1p(25.0))
    return deviation, presence, z, sev


def _event_score(region_series: list[Series], idx: int, span: int,
                 observability: float) -> tuple[float, list[dict]]:
    """Region event score 0-100 at bucket idx, with its per-category drivers.

    Deviation dominates because it is observability-invariant; the presence term
    keeps a chronically busy region from scoring zero just for being consistent,
    and is damped by that region's share of global volume so dense English-wire
    coverage does not read as instability.
    """
    damp = 1.0 / (1.0 + 3.0 * observability)
    dev_total = pres_total = 0.0
    drivers: list[dict] = []
    for s in region_series:
        deviation, presence, z, sev = _series_score(s, idx, span)
        if deviation == 0.0 and presence == 0.0:
            continue
        dev_total += deviation
        pres_total += presence * damp
        drivers.append({
            "category": s.category,
            "z": round(z, 2),
            "severity": round(sev, 3),
            "deviation": round(deviation, 3),
            "presence": round(presence * damp, 3),
        })
    raw = max(0.0, dev_total + 0.5 * pres_total)
    score = 100.0 * (1.0 - math.exp(-raw / 1.5))
    drivers.sort(key=lambda d: -(d["deviation"] + d["presence"]))
    return score, drivers


def _posture(series: dict, region_roll: dict, buckets_populated: int,
             cfg: Config, edges: list[int]) -> tuple[dict, dict]:
    """Global posture plus per-region combined scores.

    combined = PRIOR_WEIGHT * structural prior + (1 - PRIOR_WEIGHT) * event score.
    Trend is the signed delta against the same computation 24h earlier, with a
    +/-1 point deadband; it reads 0 until history reaches back that far.
    """
    span = max(1, 60 // cfg.bucket_minutes)              # one hour of buckets
    day_back = int(24 * 60 / cfg.bucket_minutes)
    idx = len(edges) - 1
    global_volume = sum(sum(s.counts) for s in series.values()) or 1

    by_region: dict[str, list[Series]] = {}
    for (region, _category), s in series.items():
        by_region.setdefault(region, []).append(s)

    region_scores: dict[str, dict] = {}
    for region, group in by_region.items():
        volume = sum(sum(s.counts) for s in group)
        observability = volume / global_volume
        score, drivers = _event_score(group, idx, span, observability)
        prior = prior_for(region)
        combined = PRIOR_WEIGHT * prior + (1.0 - PRIOR_WEIGHT) * score

        trend = 0.0
        trend_status = "cold_start"
        past_idx = idx - day_back
        past_volume = sum(
            sum(s.counts[max(0, past_idx - span + 1): past_idx + 1]) for s in group
        )
        if past_idx >= span and past_volume == 0:
            # No coverage 24h back — a delta against zero is not a trend.
            trend_status = "no_history_at_t-24h"
        elif past_idx >= span:
            past, _ = _event_score(group, past_idx, span, observability)
            past_combined = PRIOR_WEIGHT * prior + (1.0 - PRIOR_WEIGHT) * past
            delta = combined - past_combined
            trend = 0.0 if abs(delta) < 1.0 else delta       # deadband
            trend_status = "ok"

        region_scores[region] = {
            "event_score": round(score, 1),
            "prior": prior,
            "combined": round(combined, 1),
            "band": band(combined),
            "trend_24h": round(trend, 1),
            "trend_status": trend_status,
            "observability_share": round(observability, 3),
            "events_window": volume,
            "drivers": drivers[:5],
        }

    ranked = sorted(region_scores.items(), key=lambda kv: -kv[1]["combined"])
    ranked = [(r, d) for r, d in ranked if r not in ("GLOBAL", "OCEAN", "POLAR")]
    if ranked:
        top = ranked[0][1]["combined"]
        mean_top = sum(d["combined"] for _, d in ranked[:5]) / min(5, len(ranked))
        index = 0.5 * top + 0.5 * mean_top
    else:
        index = 0.0

    expected_buckets = cfg.baseline_hours * 60 / cfg.bucket_minutes
    maturity = min(1.0, buckets_populated / expected_buckets)
    learning = maturity < 0.5 or buckets_populated < cfg.min_buckets_for_forecast

    drivers = []
    for region, d in ranked[:5]:
        for drv in d["drivers"][:2]:
            drivers.append({"region": region, **drv})

    posture = {
        "index": round(index, 1),
        "level": band(index),
        "method": "0.5*top region + 0.5*mean(top5 regions), each region "
                  f"{PRIOR_WEIGHT:.2f} prior / {1 - PRIOR_WEIGHT:.2f} event score",
        "prior_weight": PRIOR_WEIGHT,
        "drivers": drivers,
        "baseline_maturity": round(maturity, 3),
        "learning_mode": learning,
        "caveat": (
            "event scores are deviation-first and damped by regional media "
            "share; priors are hand-set judgement, see priors.py. Index is a "
            "relative dial for this installation, not an absolute danger measure"
        ),
    }
    if learning:
        posture["learning_note"] = (
            "baselines still settling - scores are served but alerting on them "
            "is not yet advised"
        )
    return posture, region_scores


def _correlations(series: dict, cfg: Config, min_samples: int = 8) -> list[dict]:
    """Pearson correlation between co-spiking series. Sample count is reported."""
    active = [
        s for s in series.values()
        if s.observed >= min_samples and s.category != "orbital"
    ]
    active.sort(key=lambda s: -sum(s.counts))
    active = active[:12]
    out: list[dict] = []
    for i, a in enumerate(active):
        for b in active[i + 1:]:
            r = _pearson(a.counts, b.counts)
            if r is None or abs(r) < 0.5:
                continue
            out.append({
                "a": f"{a.region}/{a.category}",
                "b": f"{b.region}/{b.category}",
                "r": round(r, 3),
                "samples": min(a.observed, b.observed),
                "note": "correlation over shared time buckets; not causation",
            })
    out.sort(key=lambda d: -abs(d["r"]))
    return out[:10]


def _pearson(xs: list[int], ys: list[int]) -> float | None:
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    dx = math.sqrt(sum((xs[i] - mx) ** 2 for i in range(n)))
    dy = math.sqrt(sum((ys[i] - my) ** 2 for i in range(n)))
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def _coverage(store: Store, buckets_in_window: int, buckets_populated: int,
              edges: list[int], cfg: Config, known_at: float | None = None) -> dict:
    totals = store.totals(known_at)
    span_h = 0.0
    if totals["first_ts"] and totals["last_ts"]:
        span_h = (totals["last_ts"] - totals["first_ts"]) / 3600.0
    return {
        "events_total": totals["events"],
        "by_source": totals["by_source"],
        "history_span_hours": round(span_h, 2),
        "buckets_in_window": buckets_in_window,
        # How many of those hold anything. The gap between the two is the
        # difference between a settled baseline and an empty grid.
        "buckets_populated": buckets_populated,
        "first_event_ts": totals["first_ts"],
        "last_event_ts": totals["last_ts"],
        # Collector health is current state with no history behind it, so it
        # cannot be replayed. Under a knowledge cutoff it is still the live
        # reading, and says so rather than pretending to be historical.
        "collectors": store.collector_states(),
        "collectors_are_live": True,
        "forecast_ready": span_h >= (cfg.min_buckets_for_forecast * cfg.bucket_minutes / 60),
    }
