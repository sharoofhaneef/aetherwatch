"""ISS ground track. No threat semantics — this is the sweep hand on the dial."""

from __future__ import annotations

import time

from ..model import Event, stable_uid
from .base import http_get, register

URL = "https://api.wheretheiss.at/v1/satellites/25544"


@register("iss")
def collect() -> list[Event]:
    doc = http_get(URL, as_json=True)
    ts = float(doc.get("timestamp") or time.time())
    minute = int(ts // 60) * 60
    return [
        Event(
            uid=stable_uid("iss", minute),
            ts=float(minute),
            source="iss",
            category="orbital",
            title=(
                f"ISS {doc.get('latitude', 0):.2f},{doc.get('longitude', 0):.2f} "
                f"alt {doc.get('altitude', 0):.1f}km v {doc.get('velocity', 0):.0f}km/h"
            ),
            severity=0.0,
            lat=float(doc.get("latitude")),
            lon=float(doc.get("longitude")),
            raw={"altitude_km": doc.get("altitude"),
                 "velocity_kmh": doc.get("velocity"),
                 "visibility": doc.get("visibility")},
        )
    ]
