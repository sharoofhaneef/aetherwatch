"""Verify the agent-sized digest reduces the contract without losing its caveats.

Run it directly: `.venv/Scripts/python tests/test_digest.py`. No test framework —
the project has none, and this needs none.

`digest.build` is a pure function of a snapshot dict, so every case here is a
hand-built document. That matters: the failure this module exists to prevent is
a caveat quietly not travelling, and a synthetic snapshot is the only way to
assert on a `weak` flag that the live data may not happen to contain today.
"""
import time

from worldmonitor import digest

NOW = 1_788_700_000.0          # fixed, so the run is reproducible
HOUR = 3600


def check(label, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  {detail}" if detail else ""))
    assert cond, label


def make_snapshot(**over):
    """A schema-4 document with everything present and nothing alarming."""
    doc = {
        "schema_version": 4,
        "callsign": "AETHERWATCH",
        "producer": "worldmonitor/0.1.0",
        "generated_at": NOW,
        "generated_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW)),
        "as_of": NOW - 900,
        "as_of_note": "analysis anchored to the last complete bucket",
        "known_at": None,
        "posture": {
            "index": 37.5, "level": "ELEVATED", "prior_weight": 0.4,
            "baseline_maturity": 1.0, "learning_mode": False,
            "caveat": "event scores are deviation-first and damped by regional media share",
            "drivers": [{"region": "MIDDLE_EAST", "category": "conflict", "z": 0.07}],
        },
        "hotspots": [
            {"region": "MIDDLE_EAST", "combined": 43.6, "band": "ELEVATED",
             "trend_24h": 11.4, "trend_status": "ok", "event_score": 31.3},
            {"region": "S_ASIA", "combined": 31.5, "band": "ELEVATED",
             "trend_24h": 11.0, "trend_status": "ok", "event_score": 20.1},
            {"region": "E_ASIA", "combined": 29.2, "band": "NOMINAL",
             "trend_24h": 13.2, "trend_status": "ok", "event_score": 18.0},
            {"region": "AFRICA", "combined": 26.3, "band": "NOMINAL",
             "trend_24h": 1.0, "trend_status": "ok", "event_score": 15.0},
        ],
        "escalation": {
            "as_of": NOW - 3600,
            "regions": [
                {"region": "S_ASIA", "escalation_z": 1.34,
                 "quadrant": "escalating_attention_unknown",
                 "structurally_thin": False, "status": "ok",
                 "gdelt_attention_z": None},
                {"region": "OCEANIA", "escalation_z": 0.27,
                 "quadrant": "nominal_attention_unknown",
                 "structurally_thin": True, "status": "ok",
                 "gdelt_attention_z": 2.9},
                {"region": "EUROPE", "escalation_z": None, "quadrant": None,
                 "structurally_thin": False, "status": "insufficient_history"},
            ],
        },
        "briefing": {
            "cards": [
                {"id": "c0", "kind": "verdict", "certainty": "MEASURED",
                 "headline": "Global posture: ELEVATED (37.5)", "body": ["..."]},
                {"id": "c1", "kind": "anomaly", "certainty": "PROVISIONAL",
                 "region": "N_AMERICA", "headline": "headline activity off a near-zero base"},
                {"id": "c4", "kind": "ground_truth", "certainty": "OBSERVED",
                 "region": "N_AMERICA", "headline": "Hurricane Lowell"},
                {"id": "c5", "kind": "ground_truth", "certainty": "OBSERVED",
                 "region": "N_AMERICA", "headline": "Hurricane Marie"},
                {"id": "c6", "kind": "ground_truth", "certainty": "OBSERVED",
                 "region": "N_AMERICA", "headline": "Hurricane Karina"},
                {"id": "c7", "kind": "headline", "certainty": "OBSERVED",
                 "region": "MIDDLE_EAST", "headline": "Iran warns of response"},
                {"id": "c8", "kind": "headline", "certainty": "OBSERVED",
                 "region": "E_ASIA", "headline": "Port reopens after floods"},
                {"id": "c11", "kind": "limits", "certainty": "MEASURED",
                 "headline": "What this cannot tell you"},
            ],
            "certainty_vocabulary": {"OBSERVED": "...", "MEASURED": "...",
                                     "PROVISIONAL": "..."},
        },
        "coverage": {
            "events_total": 69762, "history_span_hours": 721.9,
            "collectors_are_live": True, "forecast_ready": True,
            "collectors": [{"name": "gdelt", "last_error": None}],
        },
        # Bulk the digest must drop entirely.
        "map_points": [{"lat": 1.0, "lon": 2.0, "severity": 0.9}] * 500,
        "top_events_1h": [{"title": "x", "severity": 0.9}] * 40,
        "regions": {"AFRICA": {"events_window": 5462}},
        "forecasts": [{"region": "N_AMERICA", "expected": 28.2}],
        "correlations": [{"a": "x", "b": "y", "r": 0.8}],
    }
    doc.update(over)
    return doc


print("\nA. a complete, healthy snapshot reduces cleanly")
d = digest.build(make_snapshot(), now=NOW)
check("schema versions recorded", d["digest_schema_version"] == 2
      and d["snapshot_schema_version"] == 4)
check("hotspots capped", len(d["hotspots"]) == digest.HOTSPOT_CAP, str(len(d["hotspots"])))
check("escalation capped and unscored regions dropped",
      len(d["escalation"]) == 2 and all(e["escalation_z"] is not None for e in d["escalation"]))
check("notable capped", len(d["notable"]) <= digest.NOTABLE_CAP, str(len(d["notable"])))
check("text under the cap", len(d["text"]) <= digest.TEXT_CAP, f"{len(d['text'])} chars")
check("no caveat needed on fresh healthy data", d["warnings"] == [], str(d["warnings"]))

print("\nB. display payload does not travel")
for key in ("map_points", "top_events_1h", "regions", "forecasts", "correlations"):
    check(f"{key} dropped", key not in d)
check("digest is small", len(str(d)) < 6000, f"{len(str(d))} chars")

print("\nC. no single card kind fills the notable list")
kinds = [n["kind"] for n in d["notable"]]
check("three hurricanes do not crowd out the wire",
      kinds.count("ground_truth") <= digest.KIND_CAP, str(kinds))
check("a headline survived", "headline" in kinds, str(kinds))
check("verdict and limits excluded", "verdict" not in kinds and "limits" not in kinds)
check("certainty travels with every headline",
      all(n["certainty"] in ("OBSERVED", "MEASURED", "PROVISIONAL") for n in d["notable"]))

print("\nD. flags survive the reduction")
check("a thin escalation region stays flagged",
      any(e["thin"] for e in d["escalation"] if e["region"] == "OCEANIA"))
check("gdelt_attention_z is not carried",
      all("gdelt_attention_z" not in e for e in d["escalation"]))
check("posture caveat travels", len(d["posture"]["caveat"]) > 20)
check("posture caveat is in the rendering", "relative" in d["text"] or "deviation" in d["text"])

print("\nE. a trend the producer will not stand behind carries no number")
snap = make_snapshot()
snap["hotspots"][0]["trend_status"] = "insufficient_history"
d2 = digest.build(snap, now=NOW)
check("trend nulled, status kept", d2["hotspots"][0]["trend_24h"] is None
      and d2["hotspots"][0]["trend_status"] == "insufficient_history")
check("rendering says so rather than omitting it",
      "not established" in d2["text"], d2["text"].splitlines()[5])

print("\nF. stale data announces itself")
old = make_snapshot()
old["as_of"] = NOW - 5 * 24 * HOUR
d3 = digest.build(old, now=NOW)
check("age warning present", any("days old" in w for w in d3["warnings"]), str(d3["warnings"]))
check("warning reaches the text", "days old" in d3["text"])
check("stale collector liveness is not asserted",
      d3["coverage"]["collectors_are_live"] is None)
fresh = digest.build(make_snapshot(as_of=NOW - 600), now=NOW)
check("a fresh reading raises no age warning",
      not any("old" in w for w in fresh["warnings"]), str(fresh["warnings"]))

print("\nG. learning_mode and collector failures surface")
warming = make_snapshot()
warming["posture"]["learning_mode"] = True
warming["coverage"]["collectors"] = [{"name": "gdelt", "last_error": "timeout"}]
warming["coverage"]["forecast_ready"] = False
warming["coverage"]["history_span_hours"] = 12.0
d4 = digest.build(warming, now=NOW)
joined = " | ".join(d4["warnings"])
check("learning_mode warned", "learning_mode" in joined)
check("failing collector named", "gdelt" in joined)
check("forecast readiness warned", "forecast" in joined)
check("thin history warned", "only 12h of history" in joined, joined)
check("still under the text cap with every caveat present",
      len(d4["text"]) <= digest.TEXT_CAP, f"{len(d4['text'])} chars")

print("\nH. older schemas degrade instead of raising")
for version in (1, 2, 3):
    snap = make_snapshot(schema_version=version)
    if version < 3:
        snap.pop("briefing")
    if version < 2:
        snap.pop("escalation")
    dv = digest.build(snap, now=NOW)
    check(f"schema {version} builds", isinstance(dv["text"], str) and dv["text"])
    check(f"schema {version} omits rather than invents",
          (dv["notable"] == [] if version < 3 else dv["notable"] != []))
check("a pre-briefing snapshot says so",
      any("predates" in w for w in digest.build(
          {"schema_version": 1, "posture": {}}, now=NOW)["warnings"]))

print("\nI. a replay is labelled as one")
d5 = digest.build(make_snapshot(known_at=NOW - HOUR), now=NOW)
check("replay warned", any("replay" in w for w in d5["warnings"]))
check("known_at carried", d5["known_at"] == NOW - HOUR)

print("\nJ. an empty document does not crash the reducer")
d6 = digest.build({}, now=NOW)
check("builds from nothing", isinstance(d6["text"], str))
check("no fabricated posture", d6["posture"]["index"] is None)

print("\nK. the text cap is enforced by dropping items, not by cutting sentences")
loud = make_snapshot()
loud["briefing"]["cards"] = [
    {"id": f"c{i}", "kind": "headline", "certainty": "OBSERVED", "region": "EUROPE",
     "headline": "x" * 150} for i in range(20)
]
d7 = digest.build(loud, now=NOW)
check("still capped", len(d7["text"]) <= digest.TEXT_CAP, f"{len(d7['text'])} chars")
check("ends on a whole sentence", d7["text"].rstrip().endswith("."), d7["text"][-40:])
check("the vocabulary note survived", "PROVISIONAL =" in d7["text"])

print("\nall checks passed")

print("\nL. weakness survives structured and text reduction")
weak = make_snapshot()
weak["escalation"]["regions"][0]["weak"] = True
reduced = digest.build(weak, now=NOW)
check("weak flag retained", reduced["escalation"][0]["weak"] is True)
check("weak value qualified as thin", reduced["escalation"][0]["thin"] is True)
check("weak text qualified", "thin data" in reduced["text"])

print("\nM. excessive qualifications withhold values instead of cutting warnings")
overflow = digest.build(make_snapshot(), now=NOW)
overflow["warnings"] = ["Required qualification. " * 1000]
text = digest.render_text(overflow)
check("overflow stays within cap", len(text) <= digest.TEXT_CAP)
check("overflow explicitly withholds measurements", "measurements withheld" in text)
check("overflow points to full qualifications", "structured digest warnings" in text)
check("overflow does not quote unqualified posture", "37.5" not in text)
check("structured warnings untouched", len(overflow["warnings"][0]) > digest.TEXT_CAP)