"""CAMEO field extraction, shared by the live insert path and the backfill.

GDELT's export CSV carries the fields that actually describe an event —
QuadClass, Goldstein, tone, mention counts, both actors — while the title we
synthesize from them is template text. Those fields were only ever kept inside
the `raw` JSON blob, so nothing could index or aggregate them.

Both the insert path and the backfill call `columns_from_raw` so they can never
drift. A backfill that parsed differently from the live path would give history
a different quad mix than the current bucket, which is exactly the fabricated
baseline the escalation model must not have.
"""

from __future__ import annotations

import json
from typing import Any

# Column order is the contract between store.insert_events, the backfill UPDATE
# and the escalation queries. Change it in one place only.
CAMEO_COLUMNS = (
    "quad",          # CAMEO QuadClass 1..4; 4 == material conflict
    "root",          # CAMEO event root code, zero-padded TEXT ("02" != "20")
    "goldstein",     # -10..+10 conflict/cooperation scale
    "tone",          # average document tone
    "mentions",      # NumMentions: how hard the story is being pushed
    "num_sources",   # NumSources: how many distinct outlets carry it
    "actor1",
    "actor2",
    "actor1_code",
    "actor2_code",
)


def _int(value: Any) -> int | None:
    """Parse ints that may arrive as "3", 3, or 8.0."""
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def columns_from_raw(raw: Any) -> tuple:
    """Extract the CAMEO columns from an event's raw payload.

    Accepts the dict a collector holds or the JSON text the store persists.
    Rows from non-GDELT collectors simply have none of these keys and come back
    as all-None, which is what the escalation queries filter on.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            raw = {}
    if not isinstance(raw, dict):
        raw = {}

    # The JSON is mixed-typed: quad arrives as the string "3", goldstein as a
    # number, mentions as 8.0. Cast explicitly rather than trusting SQLite's
    # column affinity to guess.
    root = _text(raw.get("root"))
    if root is not None:
        # Zero padding is part of the code's identity: CAMEO 02 (appeal) and
        # 20 (mass violence) are different events.
        root = root.zfill(2)

    return (
        _int(raw.get("quad")),
        root,
        _float(raw.get("goldstein")),
        _float(raw.get("tone")),
        _int(raw.get("mentions")),
        _int(raw.get("sources")),
        _text(raw.get("actor1")),
        _text(raw.get("actor2")),
        _text(raw.get("actor1_code")),
        _text(raw.get("actor2_code")),
    )
