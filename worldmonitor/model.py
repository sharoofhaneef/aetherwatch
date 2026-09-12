"""Normalized event model plus region/category vocabulary.

Every collector emits Event objects; nothing downstream ever sees a raw feed
format. `uid` is the dedupe key and must be stable across polls.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from typing import Any

# Categories are the analysis axis. Keep this list closed — an unknown category
# from a collector is a bug, not a new category.
CATEGORIES = (
    "conflict",       # material/verbal conflict, fighting, assault
    "protest",        # demonstrations, strikes, civil unrest
    "diplomacy",      # statements, negotiations, agreements
    "cooperation",    # material aid, economic cooperation
    "seismic",        # earthquakes
    "wildfire",
    "storm",
    "volcano",
    "flood",
    "hazard",        # other natural hazards (drought, landslide, ice, extreme temp)
    "space_weather",
    "headline",       # newswire item, no structured actor
    "market",
    "politics", "economy", "energy", "health", "humanitarian", "cyber",
    "orbital",        # telemetry, no threat semantics
)

REGIONS = (
    "N_AMERICA",
    "S_AMERICA",
    "EUROPE",
    "AFRICA",
    "MIDDLE_EAST",
    "C_ASIA",
    "S_ASIA",
    "E_ASIA",
    "SE_ASIA",
    "OCEANIA",
    "POLAR",
    "OCEAN",
    "GLOBAL",
)

# Rough lat/lon boxes, evaluated in order; first hit wins. Coarse by design —
# the analyzer needs stable buckets, not cartographic accuracy.
_REGION_BOXES: tuple[tuple[str, float, float, float, float], ...] = (
    ("POLAR", -90.0, -60.0, -180.0, 180.0),
    ("POLAR", 66.0, 90.0, -180.0, 180.0),
    ("MIDDLE_EAST", 12.0, 42.0, 25.0, 63.0),
    ("EUROPE", 36.0, 71.0, -25.0, 45.0),
    ("AFRICA", -35.0, 37.0, -20.0, 52.0),
    ("C_ASIA", 35.0, 56.0, 46.0, 88.0),
    ("S_ASIA", 5.0, 38.0, 60.0, 92.0),
    ("SE_ASIA", -11.0, 29.0, 92.0, 141.0),
    ("E_ASIA", 20.0, 55.0, 100.0, 150.0),
    ("E_ASIA", 29.0, 71.0, 88.0, 180.0),
    ("OCEANIA", -50.0, 0.0, 110.0, 180.0),
    ("OCEANIA", -50.0, 0.0, -180.0, -130.0),
    ("N_AMERICA", 7.0, 84.0, -170.0, -50.0),
    ("S_AMERICA", -56.0, 13.0, -82.0, -34.0),
)


def region_for(lat: float | None, lon: float | None) -> str:
    """Map coordinates to a coarse region bucket."""
    if lat is None or lon is None:
        return "GLOBAL"
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return "GLOBAL"
    for name, lat0, lat1, lon0, lon1 in _REGION_BOXES:
        if lat0 <= lat <= lat1 and lon0 <= lon <= lon1:
            return name
    return "OCEAN"


@dataclass
class Event:
    """One observation from one feed, normalized."""

    uid: str              # stable dedupe key
    ts: float             # event time, unix seconds UTC
    source: str           # collector name
    category: str
    title: str
    severity: float       # 0.0 .. 1.0, comparable across collectors
    lat: float | None = None
    lon: float | None = None
    region: str = "GLOBAL"
    country: str | None = None
    url: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category: {self.category}")
        self.severity = max(0.0, min(1.0, float(self.severity)))
        if self.region == "GLOBAL" and self.lat is not None:
            self.region = region_for(self.lat, self.lon)
        if self.region not in REGIONS:
            raise ValueError(f"unknown region: {self.region}")
        self.title = " ".join(self.title.split())[:400]

    def as_row(self) -> tuple:
        return (
            self.uid,
            self.ts,
            self.source,
            self.category,
            self.title,
            self.severity,
            self.lat,
            self.lon,
            self.region,
            self.country,
            self.url,
            json.dumps(self.raw, separators=(",", ":"), default=str),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Observation:
    """One value of a named series at an instant.

    Deliberately not an Event. There is no uid because there is nothing to
    dedupe against — the series is identified by `series_id` and the instant by
    `ts`. There is no severity because a price is not a danger level, and no
    lat/lon because a value has no location.

    `ts` is the instant the value describes. `ingested` is set by the store when
    the row lands, so a caller cannot fabricate one and no reader can be handed
    a value before it was known.
    """

    series_id: str
    ts: float
    value: float


@dataclass(frozen=True)
class Series:
    """Registry entry describing what a series_id means."""

    series_id: str
    source: str
    domain: str          # financial|market|tech|geopolitics|military|calamities
    unit: str            # usd|probability|percent|count|index
    label: str | None = None


def stable_uid(*parts: Any) -> str:
    """Deterministic short id from source-native identifying parts."""
    joined = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]
