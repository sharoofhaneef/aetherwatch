"""USGS seismic feed (all quakes, trailing hour)."""

from __future__ import annotations

from ..model import Event, stable_uid
from .base import clamp, http_get, register

URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson"
MONTH_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_month.geojson"


def _parse(doc: dict) -> list[Event]:
    out: list[Event] = []
    for f in doc.get("features", []):
        p = f.get("properties") or {}
        g = (f.get("geometry") or {}).get("coordinates") or [None, None, None]
        mag = p.get("mag")
        if mag is None:
            continue
        out.append(
            Event(
                uid=stable_uid("usgs", f.get("id")),
                ts=(p.get("time") or 0) / 1000.0,
                source="usgs",
                category="seismic",
                title=f"M{mag} {p.get('place') or 'unknown location'}",
                # M2 -> ~0.1, M6 -> ~0.65, M8+ -> ~0.9
                severity=clamp((float(mag) - 1.0) / 8.0),
                lat=g[1],
                lon=g[0],
                url=p.get("url"),
                raw={"mag": mag, "depth_km": g[2], "tsunami": p.get("tsunami"),
                     "felt": p.get("felt"), "alert": p.get("alert")},
            )
        )
    return out


def backfill_month() -> list[Event]:
    """M2.5+ for the trailing 30 days — instant seismic baseline."""
    return _parse(http_get(MONTH_URL, as_json=True))


@register("usgs")
def collect() -> list[Event]:
    return _parse(http_get(URL, as_json=True))
