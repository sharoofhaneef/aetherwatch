"""Curated regional priors.

A pure deviation index reads a chronically violent region as "nominal" because
violence *is* its baseline, and reads a heavily-reported quiet region as hot
because English-language wires cover it densely. The fix is two-part:

1. Score regions on deviation from their *own* baseline (handled in analyzer),
   which cancels most observability bias.
2. Blend that against a hand-set prior for the region's structural risk, so a
   quiet hour in a war zone still outranks a busy hour in a calm one.

These priors are judgement calls, not measurements. They are deliberately
coarse, they are the one place in this project where a human opinion is baked
into a number, and they are meant to be edited. Anything reading the snapshot
should treat `posture.prior_weight` as the disclosure that this happened.
"""

from __future__ import annotations

# 0-100 structural risk. Reference points: OCEANIA 12 = stable democracies,
# low conflict exposure; MIDDLE_EAST 62 = multiple active conflicts and
# chronic escalation risk. Reviewed 2026-09-04.
REGION_BASELINE_RISK: dict[str, float] = {
    "MIDDLE_EAST": 62.0,
    "AFRICA": 54.0,
    "S_ASIA": 48.0,
    "C_ASIA": 42.0,
    "E_ASIA": 40.0,
    "EUROPE": 38.0,
    "SE_ASIA": 34.0,
    "S_AMERICA": 33.0,
    "N_AMERICA": 25.0,
    "OCEANIA": 12.0,
    "POLAR": 5.0,
    "OCEAN": 5.0,
    "GLOBAL": 20.0,
}

# Blend: combined = PRIOR_WEIGHT * prior + (1 - PRIOR_WEIGHT) * event_score.
PRIOR_WEIGHT = 0.40

# Bands for the 0-100 combined scale.
BANDS = (
    (81.0, "CRITICAL"),
    (66.0, "SEVERE"),
    (51.0, "HIGH"),
    (31.0, "ELEVATED"),
    (0.0, "NOMINAL"),
)


def prior_for(region: str) -> float:
    return REGION_BASELINE_RISK.get(region, 20.0)


def band(score: float) -> str:
    for threshold, name in BANDS:
        if score >= threshold:
            return name
    return "NOMINAL"
