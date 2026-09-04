"""Crypto majors as a always-on risk-appetite proxy (24/7, no market hours)."""

from __future__ import annotations

import time

from ..model import Event, stable_uid
from .base import clamp, http_get, register

URL = (
    "https://api.coingecko.com/api/v3/simple/price"
    "?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true"
)


@register("markets")
def collect() -> list[Event]:
    doc = http_get(URL, as_json=True)
    now = time.time()
    hour = int(now // 3600) * 3600
    out: list[Event] = []
    for asset, data in doc.items():
        change = float(data.get("usd_24h_change") or 0.0)
        out.append(
            Event(
                uid=stable_uid("markets", asset, hour),
                ts=float(hour),
                source="markets",
                category="market",
                title=f"{asset.upper()} ${data.get('usd', 0):,.0f} "
                      f"({change:+.2f}% 24h)",
                # A 10% daily move is a full-scale reading.
                severity=clamp(abs(change) / 10.0),
                region="GLOBAL",
                raw={"asset": asset, "usd": data.get("usd"), "change_24h": change},
            )
        )
    return out
