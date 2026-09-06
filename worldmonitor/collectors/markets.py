"""Crypto majors as a always-on risk-appetite proxy (24/7, no market hours)."""

from __future__ import annotations

import time

from ..model import Event, Observation, Series, stable_uid
from .base import Batch, clamp, http_get, register

URL = (
    "https://api.coingecko.com/api/v3/simple/price"
    "?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true"
)


@register("markets")
def collect() -> Batch:
    """Crypto majors as price series, plus a display row.

    Price and 24h change are emitted as **observations**. A price is not an
    event: it has no location, nothing to dedupe against, and it does not stop
    being informative at 30 days the way a wire story does. The Event kept
    alongside is a display artefact — note that its `severity`,
    `abs(24h_change)/10`, is a price move coerced into a danger score, which is
    a category error the observations do not repeat.
    """
    doc = http_get(URL, as_json=True)
    now = time.time()
    hour = int(now // 3600) * 3600
    out: list[Event] = []
    obs: list[Observation] = []
    series: list[Series] = []
    for asset, data in doc.items():
        change = float(data.get("usd_24h_change") or 0.0)
        price = float(data.get("usd") or 0.0)
        for kind, unit, value in (("usd", "usd", price),
                                  ("change24h", "percent", change)):
            sid = f"price:crypto:{asset}:{kind}"
            series.append(Series(series_id=sid, source="markets",
                                 domain="financial", unit=unit,
                                 label=f"{asset} {kind}"))
            obs.append(Observation(series_id=sid, ts=float(hour), value=value))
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
    return Batch(out, observations=tuple(obs), series=tuple(series))
