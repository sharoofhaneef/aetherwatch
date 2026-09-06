"""Markdown intelligence dossier.

A search box answers questions you already thought to ask. A dossier is the
written artefact: what moved, who is reporting it, how independently, and what
the numbers will not support. Every claim carries its sample count, and the
limits section is not optional — it is generated from the same data.

Named `dossier` rather than `brief` to keep it distinct from `narrative.py`,
which builds the snapshot's `briefing` cards. They are different products for
different readers — this one is a document you ask for and keep, that one is a
live panel regenerated every minute — and two things called "brief" in one
codebase is a bug waiting for whoever reads it next.
"""

from __future__ import annotations

import time
from typing import Any

from . import CALLSIGN, __version__
from .config import CONFIG, Config
from .research import (compare, corroboration, entity_profile, framing,
                       search, spikes)
from .snapshot import read as read_snapshot
from .store import Store


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts)) + "Z"


def _evidence(hits: list[dict], limit: int = 6) -> list[str]:
    out = []
    for h in hits[:limit]:
        label = h.get("outlet") or h["source"]
        url = h.get("url")
        title = h["title"].replace("|", "/")
        out.append(f"- `{_iso(h['ts'])}` **{label}** — {title}"
                   + (f" [link]({url})" if url else ""))
    return out


def entity_dossier(store: Store, entity: str, days: float = 7.0) -> str:
    p = entity_profile(store, entity, days=days)
    if p.get("status") == "no_events":
        return (f"# {entity} — no coverage\n\nNothing in the last {days:g} days. "
                f"The store only knows what its feeds carried; absence here is "
                f"not evidence of absence in the world.\n")
    c = corroboration(store, entity, hours=days * 24)
    f = framing(store, entity, days=days)

    lines = [
        f"# {entity} — {days:g}-day dossier",
        "",
        f"*{CALLSIGN} {__version__} · generated {_iso(time.time())} · "
        f"{p['events']} mentions across {p['independent_sources']} feed types*",
        "",
        "## Volume and provenance",
        "",
        f"- **{p['events']}** mentions in {days:g} days"
        f" ({', '.join(f'{k} {v}' for k, v in sorted(p['sources'].items(), key=lambda kv: -kv[1]))})",
        f"- Publisher countries: "
        + (", ".join(f"{k} ({v})" for k, v in sorted(
            c["publisher_countries"].items(), key=lambda kv: -kv[1])) or "none — structured feeds only"),
        f"- Independence assessment: **{c['confidence']}** "
        f"({c['independent_publisher_countries']} distinct publisher countries in {days * 24:g}h)",
    ]
    if p["tone"]["mean"] is not None:
        lines.append(f"- Mean GDELT coverage tone: **{p['tone']['mean']}** "
                     f"(n={p['tone']['samples']}; negative = more negative coverage)")
    lines += ["", "## Who it appears with", ""]
    if p["co_occurring"]:
        for co in p["co_occurring"][:8]:
            lines.append(f"- {co['entity']} — {co['events']} shared items")
    else:
        lines.append("- no co-occurring countries above threshold")

    lines += ["", "## Highest-severity items", ""] + _evidence(p["top_events"], 8)
    lines += ["", "## Most recent", ""] + _evidence(p["latest"], 6)

    lines += ["", "## Framing across publishers", ""]
    if f.get("status") == "insufficient_coverage":
        lines.append(f"Not enough headline coverage to compare framing "
                     f"(need {f['needed_docs_per_group']} headlines per outlet group; "
                     f"have {f['groups']}).")
    else:
        for group, detail in f["groups"].items():
            terms = ", ".join(f"`{t['term']}`" for t in detail["distinctive_terms"][:8])
            lines.append(f"- **{group}** ({detail['documents']} headlines): {terms}")
        lines.append("")
        lines.append(f"*{f['caveat']}*")

    lines += [
        "",
        "## Limits of this dossier",
        "",
        f"- {p['caveat']}",
        f"- {c['caveat']}",
        "- Coverage volume tracks media attention, not ground truth. A quiet"
        " region may be uncovered rather than calm.",
        "",
    ]
    return "\n".join(lines)


def situation_dossier(store: Store, days: float = 2.0,
                    cfg: Config = CONFIG) -> str:
    snap = read_snapshot(cfg) or {}
    posture = snap.get("posture", {})
    sp = spikes(store, hours=days * 24, baseline_days=7.0)

    lines = [
        f"# Situation dossier — {_iso(time.time())}",
        "",
        f"*{CALLSIGN} {__version__} · window {days:g}d · "
        f"{(snap.get('coverage') or {}).get('events_total', 0):,} events in store*",
        "",
        "## Posture",
        "",
        f"- Global index **{posture.get('index', 0)}** ({posture.get('level', '?')}),"
        f" {int(posture.get('prior_weight', 0) * 100)}% structural prior /"
        f" {100 - int(posture.get('prior_weight', 0) * 100)}% measured deviation",
    ]
    if posture.get("learning_mode"):
        lines.append("- **Learning mode active** — baselines still settling;"
                     " scores are served but not yet worth alerting on")
    lines += ["", "| region | score | band | 24h |", "|---|---|---|---|"]
    for h in snap.get("hotspots", [])[:8]:
        trend = ("n/a" if h.get("trend_status") != "ok"
                 else f"{h.get('trend_24h', 0):+.1f}")
        lines.append(f"| {h['region'].replace('_', ' ')} | {h.get('combined', 0):.1f}"
                     f" | {h.get('band', '?')} | {trend} |")

    lines += ["", "## Attention spikes", "",
              f"Entities running above their own 7-day baseline"
              f" (threshold {sp['threshold']}×):", ""]
    if sp["spikes"]:
        lines.append("| entity | mentions | per hour | baseline/h | excess | raw |")
        lines.append("|---|---|---|---|---|---|")
        for s in sp["spikes"][:12]:
            excess = "new" if s["new_entity"] else f"{s['excess_ratio']}×"
            raw = "-" if s["ratio"] is None else f"{s['ratio']}×"
            lines.append(f"| {s['entity']} | {s['recent_mentions']} |"
                         f" {s['recent_per_hour']} | {s['baseline_per_hour']} |"
                         f" {excess} | {raw} |")
        lines.append("")
        lines.append(f"*Excess is the entity's own rise after dividing out the "
                     f"corpus-wide change of {sp['corpus_ratio']}×; raw is before.*")
    else:
        lines.append("None above threshold.")
    lines.append("")
    lines.append(f"*{sp['caveat']}*")

    top = [s["entity"] for s in sp["spikes"][:3]]
    for entity in top:
        c = corroboration(store, entity, hours=days * 24)
        lines += ["", f"### {entity} — sourcing check", "",
                  f"- {c['mentions']} mentions, feeds: "
                  + ", ".join(f"{k} {v}" for k, v in c["sources"].items()),
                  f"- publisher countries: "
                  + (", ".join(f"{k} ({v})" for k, v in c["publisher_countries"].items())
                     or "none — structured feeds only"),
                  f"- **{c['confidence']}**"]
        # Prefer named-publisher items as evidence: a GDELT row cites whichever
        # article the extractor happened to geocode, which is often tangential.
        hits = search(store, entity=entity, days=days, limit=60)["hits"]
        hits.sort(key=lambda h: (h["source"] == "gdelt", -h["severity"]))
        lines += [""] + _evidence(hits, 4)

    anomalies = snap.get("anomalies", [])
    lines += ["", "## Statistical anomalies", ""]
    if anomalies:
        for a in anomalies[:6]:
            flag = " *(thin baseline — treat as noise)*" if a.get("weak") else ""
            lines.append(f"- {a['direction']} in **{a['region'].replace('_',' ')}"
                         f"/{a['category']}**, z={a['z']:+.1f},"
                         f" baseline confidence {a['baseline_confidence']}{flag}")
    else:
        lines.append("- none beyond 2σ")

    lines += ["", "## Limits", "",
              "- Mention counts are media attention, not incident counts.",
              "- GDELT dominates the corpus by volume; single-origin findings are"
              " labelled as such rather than presented as corroborated.",
              "- Spike ratios against a near-zero baseline are arithmetically"
              " large and epistemically weak.",
              ""]
    return "\n".join(lines)
