"""GDACS — global disaster alert and coordination system.

Adds the humanitarian-impact dimension the raw hazard feeds lack: GDACS scores
an event by population exposed, not just physical magnitude.
"""

from __future__ import annotations

import time
from calendar import timegm

import feedparser

from ..config import CONFIG
from ..model import Event, stable_uid
from .base import register

URL = "https://www.gdacs.org/xml/rss.xml"

_EVENT_TYPE = {
    "EQ": "seismic",
    "TC": "storm",
    "FL": "flood",
    "DR": "hazard",
    "WF": "wildfire",
    "VO": "volcano",
}

# GDACS alert levels are the operational trigger for real response agencies.
_ALERT_SEVERITY = {"green": 0.30, "orange": 0.65, "red": 0.92}

_MAX_AGE_S = 30 * 86400


@register("gdacs")
def collect() -> list[Event]:
    feed = feedparser.parse(URL, agent=CONFIG.user_agent)
    if getattr(feed, "bozo", 0) and not feed.entries:
        raise RuntimeError(str(getattr(feed, "bozo_exception", "parse error")))
    now = time.time()
    out: list[Event] = []
    for e in feed.entries:
        parsed = e.get("published_parsed")
        ts = float(timegm(parsed)) if parsed else now
        if now - ts > _MAX_AGE_S:
            continue
        etype = (e.get("gdacs_eventtype") or "").upper()
        alert = (e.get("gdacs_alertlevel") or "green").lower()
        try:
            lat = float(e.get("geo_lat"))
            lon = float(e.get("geo_long"))
        except (TypeError, ValueError):
            lat = lon = None
        out.append(
            Event(
                uid=stable_uid("gdacs", e.get("id") or e.get("link"),
                               e.get("gdacs_datemodified")),
                ts=ts,
                source="gdacs",
                category=_EVENT_TYPE.get(etype, "hazard"),
                title=e.get("title") or f"GDACS {etype}",
                severity=_ALERT_SEVERITY.get(alert, 0.3),
                lat=lat,
                lon=lon,
                url=e.get("link"),
                raw={"alert": alert, "event_type": etype,
                     "current": e.get("gdacs_iscurrent")},
            )
        )
    return out
