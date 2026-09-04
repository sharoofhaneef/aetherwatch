"""NASA EONET — open natural-event tracking (fires, storms, volcanoes, ice)."""

from __future__ import annotations

from datetime import datetime, timezone

from ..model import Event, stable_uid
from .base import http_get, register

URL = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=200"

_CATEGORY = {
    "wildfires": ("wildfire", 0.55),
    "severeStorms": ("storm", 0.6),
    "volcanoes": ("volcano", 0.6),
    "floods": ("flood", 0.6),
    "earthquakes": ("seismic", 0.5),
    "landslides": ("hazard", 0.5),
    "drought": ("hazard", 0.4),
    "temperatureExtremes": ("hazard", 0.5),
    "dustHaze": ("hazard", 0.35),
    "snow": ("hazard", 0.35),
    "seaLakeIce": ("hazard", 0.25),
    "manmade": ("hazard", 0.45),
    "waterColor": ("hazard", 0.25),
}


def _ts(value: str | None) -> float:
    if not value:
        return datetime.now(timezone.utc).timestamp()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return datetime.now(timezone.utc).timestamp()


@register("eonet")
def collect() -> list[Event]:
    doc = http_get(URL, as_json=True)
    out: list[Event] = []
    for ev in doc.get("events", []):
        cats = ev.get("categories") or [{}]
        cat_id = cats[0].get("id", "")
        category, base_sev = _CATEGORY.get(cat_id, ("hazard", 0.4))
        geoms = ev.get("geometry") or []
        if not geoms:
            continue
        # Newest geometry point is the current position of the event.
        g = geoms[-1]
        coords = g.get("coordinates") or []
        lat = lon = None
        if g.get("type") == "Point" and len(coords) >= 2:
            lon, lat = float(coords[0]), float(coords[1])
        mag = g.get("magnitudeValue")
        sev = base_sev
        if isinstance(mag, (int, float)) and cat_id == "severeStorms":
            sev = min(1.0, base_sev + float(mag) / 300.0)
        out.append(
            Event(
                uid=stable_uid("eonet", ev.get("id"), g.get("date")),
                ts=_ts(g.get("date")),
                source="eonet",
                category=category,
                title=ev.get("title") or cat_id,
                severity=sev,
                lat=lat,
                lon=lon,
                url=ev.get("link"),
                raw={"eonet_id": ev.get("id"), "category": cat_id,
                     "magnitude": mag, "unit": g.get("magnitudeUnit")},
            )
        )
    return out
