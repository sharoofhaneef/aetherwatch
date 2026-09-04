"""NOAA SWPC — space weather alerts and planetary K index.

Geomagnetic storms degrade HF/GPS and satellite links, so this is the layer
that couples the world monitor to RF conditions on the ground.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from ..model import Event, stable_uid
from .base import clamp, http_get, register

ALERTS_URL = "https://services.swpc.noaa.gov/products/alerts.json"
KP_URL = "https://services.swpc.noaa.gov/json/planetary_k_index_1m.json"

# NOAA scales: G (geomagnetic), R (radio blackout), S (solar radiation), 1-5.
_SCALE_RE = re.compile(r"\b([GRS])([1-5])\b")
_MAX_ALERT_AGE_S = 72 * 3600


def _ts(value: str) -> float | None:
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(
                tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
    return None


def _alerts() -> list[Event]:
    doc = http_get(ALERTS_URL, as_json=True)
    now = datetime.now(timezone.utc).timestamp()
    out: list[Event] = []
    for a in doc:
        ts = _ts(a.get("issue_datetime", ""))
        if ts is None or now - ts > _MAX_ALERT_AGE_S:
            continue
        msg = " ".join((a.get("message") or "").split())
        m = _SCALE_RE.search(msg)
        level = int(m.group(2)) if m else 0
        # Watches/warnings without a scale still matter, just less.
        sev = clamp(0.2 + 0.16 * level) if level else 0.25
        out.append(
            Event(
                uid=stable_uid("swpc-alert", a.get("product_id"),
                               a.get("issue_datetime")),
                ts=ts,
                source="swpc",
                category="space_weather",
                title=msg[:220],
                severity=sev,
                region="GLOBAL",
                raw={"product_id": a.get("product_id"),
                     "scale": m.group(0) if m else None},
            )
        )
    return out


def _kp() -> list[Event]:
    doc = http_get(KP_URL, as_json=True)
    if not doc:
        return []
    last = doc[-1]
    ts = _ts(last.get("time_tag", "").replace("T", " ").replace("Z", ""))
    if ts is None:
        return []
    kp = float(last.get("kp_index") or last.get("estimated_kp") or 0.0)
    hour = int(ts // 3600) * 3600
    return [
        Event(
            uid=stable_uid("swpc-kp", hour),
            ts=float(hour),
            source="swpc",
            category="space_weather",
            title=f"Planetary K-index {kp:.2f}",
            severity=clamp(kp / 9.0),
            region="GLOBAL",
            raw={"kp": kp, "metric": "planetary_k_index"},
        )
    ]


@register("swpc")
def collect() -> list[Event]:
    return _alerts() + _kp()
