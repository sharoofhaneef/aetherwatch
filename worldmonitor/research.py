"""Research primitives — the engine behind the CLI, the API and the briefs.

Every function returns its own sample counts and caveats alongside the numbers.
The failure mode of an intelligence tool is laundering a single wire report into
an apparent finding, so anything derived from one source says so, in the data,
not just in the UI.
"""

from __future__ import annotations

import math
import re
import time
from collections import Counter, defaultdict
from typing import Any, Sequence

from .config import CONFIG, Config
from .entities import countries_in
from .sources import BY_NAME
from .store import Store

DAY = 86400

_STOP = set("""a an the and or but if then than that this these those of in on at to for from by with
without into over under about after before during between as is are was were be been being it its it's
his her their they them we our you your he she who whom which what when where why how not no nor so
such can will would could should may might must have has had do does did done says say said new more
most other some any all two three first second says report reports amid after over into out up down
year years day days week weeks month months time times world news video live update updates""".split())

_TOKEN = re.compile(r"[a-z][a-z'’\-]{2,}")


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------

def search(store: Store, query: str = "", *, days: float = 7.0,
           sources: Sequence[str] | None = None,
           regions: Sequence[str] | None = None,
           categories: Sequence[str] | None = None,
           entity: str | None = None,
           limit: int = 100) -> dict[str, Any]:
    """Full-text + facet search. Returns hits plus how they break down."""
    since = time.time() - days * DAY
    where: list[str] = []
    args: list[Any] = []
    join = ""

    if query:
        # MATCH binds against the table's own name/alias, and parameters bind in
        # SQL text order, so this clause has to be built before the others.
        # FTS5 MATCH binds to the table name; aliasing the table breaks it.
        join += " JOIN events_fts ON events_fts.uid = e.uid "
        where.append("events_fts MATCH ?")
        args.append(_fts_query(query))
    where.append("e.ts >= ?")
    args.append(since)
    if entity:
        # An event can carry the same entity under several kinds (country AND
        # actor). Joining the raw table would count it once per kind.
        join += (" JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?)"
                 " en ON en.uid = e.uid ")
        args.insert(0, entity.upper())
    for column, values in (("e.source", sources), ("e.region", regions),
                           ("e.category", categories)):
        if values:
            where.append(f"{column} IN ({','.join('?' * len(values))})")
            args.extend(values)

    sql = ("SELECT e.uid, e.ts, e.source, e.category, e.region, e.severity,"
           " e.title, e.url, e.country, e.raw FROM events e" + join +
           " WHERE " + " AND ".join(where) + " ORDER BY e.ts DESC LIMIT ?")
    rows = store.query(sql, args + [limit])

    hits = [_row_to_hit(r) for r in rows]
    return {
        "query": query,
        "entity": entity,
        "window_days": days,
        "returned": len(hits),
        "by_source": dict(Counter(h["source"] for h in hits)),
        "by_region": dict(Counter(h["region"] for h in hits)),
        "by_outlet_country": dict(Counter(
            h["outlet_country"] for h in hits if h["outlet_country"])),
        "hits": hits,
        "caveat": "ordered by recency; counts describe the returned page only",
    }


def _fts_query(q: str) -> str:
    """Quote loose user input so FTS5 never chokes on stray syntax."""
    terms = [t for t in re.split(r"\s+", q.strip()) if t]
    return " AND ".join('"' + t.replace('"', '') + '"' for t in terms) or '""'


def _row_to_hit(r: Sequence) -> dict:
    import json
    try:
        raw = json.loads(r[9]) if r[9] else {}
    except (ValueError, TypeError):
        raw = {}
    outlet = BY_NAME.get(raw.get("feed", ""))
    return {
        "uid": r[0], "ts": r[1], "iso": _iso(r[1]), "source": r[2],
        "category": r[3], "region": r[4], "severity": round(r[5], 3),
        "title": r[6], "url": r[7], "country": r[8],
        "outlet": raw.get("feed"),
        "image_url": raw.get("image") if isinstance(raw.get("image"), str) else None,
        "outlet_country": outlet.country if outlet else None,
        "outlet_kind": outlet.kind if outlet else None,
        "tone": raw.get("tone"), "goldstein": raw.get("goldstein"),
        "mentions": raw.get("mentions"),
    }


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _dedupe(hits: list[dict], limit: int) -> list[dict]:
    """GDELT re-reports one event from many outlets; show each wording once."""
    seen: set[str] = set()
    out: list[dict] = []
    for h in hits:
        key = h["title"].split("@")[0].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
        if len(out) >= limit:
            break
    return out


# --------------------------------------------------------------------------
# entity profile
# --------------------------------------------------------------------------

def entity_profile(store: Store, entity: str, *, days: float = 7.0,
                   bucket_hours: float = 6.0) -> dict[str, Any]:
    """Everything the store knows about one entity, with provenance."""
    entity = entity.upper()
    since = time.time() - days * DAY
    rows = store.query(
        "SELECT e.uid, e.ts, e.source, e.category, e.region, e.severity,"
        " e.title, e.url, e.country, e.raw FROM events e"
        " JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?) en"
        " ON en.uid = e.uid"
        " WHERE e.ts >= ? ORDER BY e.ts DESC",
        (entity, since))
    hits = [_row_to_hit(r) for r in rows]
    if not hits:
        return {"entity": entity, "window_days": days, "events": 0,
                "status": "no_events", "caveat": "entity not seen in this window"}

    bucket_s = bucket_hours * 3600
    timeline: dict[int, int] = defaultdict(int)
    for h in hits:
        timeline[int(h["ts"] // bucket_s) * int(bucket_s)] += 1

    # co-occurring entities, from the same events
    uids = [h["uid"] for h in hits]
    co: Counter = Counter()
    for i in range(0, len(uids), 400):
        chunk = uids[i:i + 400]
        marks = ",".join("?" * len(chunk))
        for other, count in store.query(
                f"SELECT entity, COUNT(DISTINCT uid) FROM event_entities"
                f" WHERE uid IN ({marks}) AND kind='country' AND entity != ?"
                f" GROUP BY 1", chunk + [entity]):
            co[other] += count

    tones = [h["tone"] for h in hits if isinstance(h["tone"], (int, float))]
    outlets = Counter(h["outlet"] for h in hits if h["outlet"])
    outlet_countries = Counter(h["outlet_country"] for h in hits if h["outlet_country"])
    sources = Counter(h["source"] for h in hits)

    return {
        "entity": entity,
        "window_days": days,
        "events": len(hits),
        "sources": dict(sources),
        "independent_sources": len(sources),
        "outlets": dict(outlets.most_common(15)),
        "outlet_countries": dict(outlet_countries),
        "single_source": len(sources) < 2,
        "timeline": [{"ts": b, "iso": _iso(b), "count": c}
                     for b, c in sorted(timeline.items())],
        "co_occurring": [{"entity": e, "events": c} for e, c in co.most_common(12)],
        "tone": {
            "mean": round(sum(tones) / len(tones), 3) if tones else None,
            "samples": len(tones),
            "note": "GDELT AvgTone: negative is more negative coverage",
        },
        "categories": dict(Counter(h["category"] for h in hits)),
        "severity_max": max(h["severity"] for h in hits),
        "top_events": _dedupe(sorted(hits, key=lambda h: -h["severity"]), 12),
        "latest": _dedupe(hits, 12),
        "caveat": ("counts are mentions, not incidents — one incident reported by"
                   " twenty outlets counts twenty times"),
    }


# --------------------------------------------------------------------------
# comparison and framing
# --------------------------------------------------------------------------

def compare(store: Store, a: str, b: str, *, days: float = 7.0) -> dict[str, Any]:
    """Two entities side by side, plus where they are reported together."""
    pa = entity_profile(store, a, days=days)
    pb = entity_profile(store, b, days=days)
    since = time.time() - days * DAY
    joint = store.query(
        "SELECT e.uid, e.ts, e.source, e.category, e.region, e.severity,"
        " e.title, e.url, e.country, e.raw FROM events e"
        " JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?) x"
        " ON x.uid = e.uid"
        " JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?) y"
        " ON y.uid = e.uid"
        " WHERE e.ts >= ? ORDER BY e.severity DESC LIMIT 40",
        (a.upper(), b.upper(), since))
    return {
        "a": pa, "b": pb,
        "joint_events": [_row_to_hit(r) for r in joint],
        "joint_count": len(joint),
        "caveat": "joint events are co-mentions in one item, not proven linkage",
    }


def framing(store: Store, entity: str, *, days: float = 7.0,
            axis: str = "outlet_kind", min_docs: int = 12) -> dict[str, Any]:
    """How different kinds of outlet describe the same entity.

    Splits headlines mentioning the entity by outlet provenance and scores
    vocabulary with a smoothed log-odds ratio. This is the cross-domain
    comparison the corpus is actually able to support: same subject, different
    publishers, measurably different word choice.
    """
    entity = entity.upper()
    since = time.time() - days * DAY
    rows = store.query(
        "SELECT e.title, e.raw FROM events e"
        " JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?) en"
        " ON en.uid = e.uid"
        " WHERE e.source = 'rss' AND e.ts >= ?",
        (entity, since))
    import json
    groups: dict[str, list[str]] = defaultdict(list)
    for title, raw_json in rows:
        try:
            raw = json.loads(raw_json) if raw_json else {}
        except (ValueError, TypeError):
            continue
        outlet = BY_NAME.get(raw.get("feed", ""))
        if not outlet:
            continue
        key = getattr(outlet, "kind" if axis == "outlet_kind" else "country")
        groups[key].append(title)

    usable = {k: v for k, v in groups.items() if len(v) >= min_docs}
    if len(usable) < 2:
        return {
            "entity": entity, "axis": axis, "status": "insufficient_coverage",
            "groups": {k: len(v) for k, v in groups.items()},
            "needed_docs_per_group": min_docs,
            "caveat": ("fewer than two outlet groups cleared the minimum;"
                       " no framing comparison is possible"),
        }

    counts = {k: Counter(t for title in v for t in _tokens(title))
              for k, v in usable.items()}
    totals = {k: sum(c.values()) for k, c in counts.items()}
    out: dict[str, Any] = {}
    for key in usable:
        rest = Counter()
        rest_total = 0
        for other, c in counts.items():
            if other != key:
                rest.update(c)
                rest_total += totals[other]
        scored = []
        for term, n in counts[key].items():
            if n < 3:
                continue
            p = (n + 1) / (totals[key] + 2)
            q = (rest.get(term, 0) + 1) / (rest_total + 2)
            scored.append({"term": term, "count": n,
                           "count_elsewhere": rest.get(term, 0),
                           "log_odds": round(math.log(p / q), 3)})
        scored.sort(key=lambda d: -d["log_odds"])
        out[key] = {"documents": len(usable[key]), "tokens": totals[key],
                    "distinctive_terms": scored[:12]}
    return {
        "entity": entity, "axis": axis, "groups": out,
        "caveat": ("log-odds over headline tokens only; distinctive vocabulary is"
                   " not evidence of accuracy or bias direction"),
    }


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


# --------------------------------------------------------------------------
# temporal analysis
# --------------------------------------------------------------------------

def series(store: Store, *, entity: str | None = None, category: str | None = None,
           region: str | None = None, source: str | None = None,
           days: float = 7.0, bucket_hours: float = 1.0) -> list[tuple[int, int]]:
    """Dense bucketed counts for one filter — the input to lead/lag."""
    since = time.time() - days * DAY
    bucket_s = int(bucket_hours * 3600)
    where = ["e.ts >= ?"]
    args: list[Any] = [since]
    join = ""
    if entity:
        join = (" JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?)"
                " en ON en.uid = e.uid ")
        args.insert(0, entity.upper())
    for col, val in (("e.category", category), ("e.region", region), ("e.source", source)):
        if val:
            where.append(f"{col} = ?")
            args.append(val)
    rows = store.query(
        f"SELECT CAST(e.ts / {bucket_s} AS INTEGER) * {bucket_s} AS b, COUNT(*)"
        f" FROM events e{join} WHERE " + " AND ".join(where) + " GROUP BY b ORDER BY b",
        args)
    if not rows:
        return []
    start = int(since // bucket_s * bucket_s)
    end = int(time.time() // bucket_s * bucket_s)
    filled = {int(b): int(c) for b, c in rows}
    return [(b, filled.get(b, 0)) for b in range(start, end + bucket_s, bucket_s)]


def lead_lag(store: Store, a: dict, b: dict, *, days: float = 7.0,
             bucket_hours: float = 1.0, max_lag: int = 12,
             min_samples: int = 24) -> dict[str, Any]:
    """Cross-correlate two event series at a range of lags.

    Positive best_lag means series A leads B by that many buckets. Correlation
    at high lag over short series is exactly where spurious findings come from,
    so n is reported at every lag and thin series are refused outright.
    """
    sa = series(store, days=days, bucket_hours=bucket_hours, **a)
    sb = series(store, days=days, bucket_hours=bucket_hours, **b)
    xs = [c for _, c in sa]
    ys = [c for _, c in sb]
    nonzero = min(sum(1 for v in xs if v), sum(1 for v in ys if v))
    if len(xs) < min_samples or len(ys) < min_samples or nonzero < min_samples // 2:
        return {
            "a": a, "b": b, "status": "insufficient_data",
            "samples_a": sum(1 for v in xs if v), "samples_b": sum(1 for v in ys if v),
            "needed": min_samples,
            "caveat": "series too thin for a defensible cross-correlation",
        }
    results = []
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            x, y = xs[:len(xs) - lag], ys[lag:]
        else:
            x, y = xs[-lag:], ys[:len(ys) + lag]
        r = _pearson(x, y)
        if r is not None:
            results.append({"lag_buckets": lag,
                            "lag_hours": round(lag * bucket_hours, 2),
                            "r": round(r, 3), "n": len(x)})
    best = max(results, key=lambda d: abs(d["r"])) if results else None
    zero = next((d for d in results if d["lag_buckets"] == 0), None)
    return {
        "a": a, "b": b, "status": "ok", "bucket_hours": bucket_hours,
        "best": best, "at_zero_lag": zero, "curve": results,
        "interpretation": (
            f"A leads B by {best['lag_hours']}h" if best and best["lag_buckets"] > 0
            else f"B leads A by {abs(best['lag_hours'])}h" if best and best["lag_buckets"] < 0
            else "no lead/lag: strongest correlation is simultaneous")
        if best else "no correlation computable",
        "caveat": "correlation over shared buckets; not causation, and lag "
                  "selection over many lags inflates apparent significance",
    }


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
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


def spikes(store: Store, *, hours: float = 24.0, baseline_days: float = 7.0,
           kind: str = "country", min_recent: int = 8,
           multiple: float = 2.5) -> dict[str, Any]:
    """Entities whose mention rate is running well above their own baseline."""
    now = time.time()
    recent_since = now - hours * 3600
    base_since = now - baseline_days * DAY
    recent = dict(store.query(
        "SELECT en.entity, COUNT(DISTINCT en.uid) FROM event_entities en"
        " JOIN events e ON e.uid = en.uid"
        " WHERE en.kind = ? AND e.ts >= ? GROUP BY 1", (kind, recent_since)))
    base = dict(store.query(
        "SELECT en.entity, COUNT(DISTINCT en.uid) FROM event_entities en"
        " JOIN events e ON e.uid = en.uid"
        " WHERE en.kind = ? AND e.ts >= ? AND e.ts < ? GROUP BY 1",
        (kind, base_since, recent_since)))
    base_hours = max(1.0, (recent_since - base_since) / 3600)

    # Corpus-wide rate change: adding feeds, or a collector backfilling, lifts
    # every entity at once. Without dividing that out, the day you expand the
    # source list every country on earth reads as spiking.
    recent_total = sum(recent.values()) / hours
    base_total = sum(base.values()) / base_hours
    corpus_ratio = (recent_total / base_total) if base_total > 0 else 1.0

    out = []
    for entity, count in recent.items():
        if count < min_recent:
            continue
        base_rate = base.get(entity, 0) / base_hours
        recent_rate = count / hours
        ratio = recent_rate / base_rate if base_rate > 0 else float("inf")
        excess = (ratio / corpus_ratio) if corpus_ratio > 0 else ratio
        if excess >= multiple:
            out.append({
                "entity": entity,
                "recent_mentions": count,
                "recent_per_hour": round(recent_rate, 2),
                "baseline_per_hour": round(base_rate, 3),
                "ratio": round(ratio, 2) if base_rate > 0 else None,
                "excess_ratio": round(excess, 2) if excess != float("inf") else None,
                "baseline_mentions": base.get(entity, 0),
                "new_entity": base.get(entity, 0) == 0,
            })
    out.sort(key=lambda d: -(d["excess_ratio"] or 999))
    return {
        "window_hours": hours, "baseline_days": baseline_days, "kind": kind,
        "threshold": multiple,
        "corpus_ratio": round(corpus_ratio, 2),
        "spikes": out[:25],
        "caveat": ("mention rate, not incident rate; ratios are normalised by the"
                   f" corpus-wide rate change ({round(corpus_ratio, 2)}x) so feed"
                   " expansion is not read as world events"),
    }


def corroboration(store: Store, entity: str, *, hours: float = 24.0) -> dict[str, Any]:
    """How independently an entity's recent coverage is sourced."""
    since = time.time() - hours * 3600
    rows = store.query(
        "SELECT e.source, e.raw, e.title, e.url, e.ts FROM events e"
        " JOIN (SELECT DISTINCT uid FROM event_entities WHERE entity = ?) en"
        " ON en.uid = e.uid"
        " WHERE e.ts >= ?", (entity.upper(), since))
    import json
    outlets, countries, kinds = Counter(), Counter(), Counter()
    sources = Counter()
    for source, raw_json, *_ in rows:
        sources[source] += 1
        try:
            raw = json.loads(raw_json) if raw_json else {}
        except (ValueError, TypeError):
            raw = {}
        outlet = BY_NAME.get(raw.get("feed", ""))
        if outlet:
            outlets[outlet.name] += 1
            countries[outlet.country] += 1
            kinds[outlet.kind] += 1
    independent = len(countries)
    return {
        "entity": entity.upper(), "window_hours": hours, "mentions": len(rows),
        "sources": dict(sources),
        "outlets": dict(outlets),
        "publisher_countries": dict(countries),
        "publisher_kinds": dict(kinds),
        "independent_publisher_countries": independent,
        "confidence": ("corroborated" if independent >= 3 else
                       "weakly corroborated" if independent == 2 else
                       "single-origin" if independent == 1 else "structured-feed-only"),
        "caveat": ("independence is counted by country of publication, which is a"
                   " proxy: syndication means outlets often repeat one wire"),
    }
