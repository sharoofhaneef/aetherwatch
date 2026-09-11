"""World newswire RSS. Headlines carry framing that structured feeds miss."""

from __future__ import annotations

import html
import re
import time
from calendar import timegm

import feedparser

from ..config import CONFIG
from ..sources import OUTLETS
from ..model import Event, stable_uid
from .base import Batch, clamp, register

# Crude but honest lexical severity. Weights are additive, capped at 1.0.
_WEIGHTS: tuple[tuple[float, tuple[str, ...]], ...] = (
    (0.40, ("killed", "dead", "massacre", "airstrike", "air strike", "missile",
            "bombing", "explosion", "shelling", "war crimes")),
    (0.30, ("war", "invasion", "offensive", "coup", "insurgency", "hostage",
            "nuclear", "assassination")),
    (0.22, ("protest", "riot", "unrest", "crackdown", "strike", "clashes",
            "evacuat", "state of emergency")),
    (0.20, ("earthquake", "hurricane", "typhoon", "cyclone", "wildfire",
            "flood", "eruption", "tsunami", "famine", "outbreak")),
    (0.15, ("sanction", "tariff", "collapse", "default", "recession",
            "cyberattack", "ransomware", "breach")),
    (0.10, ("talks", "summit", "ceasefire", "agreement", "treaty", "election")),
)

# Small gazetteer: headline text -> region. First match wins.
_GAZETTEER: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("MIDDLE_EAST", ("israel", "gaza", "iran", "iraq", "syria", "lebanon",
                     "yemen", "saudi", "qatar", "uae", "jordan", "west bank",
                     "tehran", "houthi", "hezbollah")),
    ("EUROPE", ("ukraine", "russia", "moscow", "kyiv", "nato", "europe",
                "britain", "uk ", "france", "germany", "poland", "italy",
                "spain", "sweden", "balkan", "serbia", "greece", "turkey")),
    ("AFRICA", ("nigeria", "sudan", "ethiopia", "congo", "sahel", "mali",
                "somalia", "kenya", "egypt", "libya", "south africa", "niger",
                "chad", "morocco", "algeria", "tunisia", "zimbabwe")),
    ("S_ASIA", ("india", "pakistan", "afghan", "bangladesh", "sri lanka",
                "kashmir", "nepal")),
    ("E_ASIA", ("china", "beijing", "taiwan", "japan", "korea", "pyongyang",
                "hong kong", "tokyo", "seoul")),
    ("SE_ASIA", ("myanmar", "thailand", "vietnam", "philippines", "indonesia",
                 "malaysia", "cambodia", "singapore")),
    ("N_AMERICA", ("united states", "u.s.", "washington", "trump",
                   "canada", "mexico", "white house", "pentagon")),
    ("S_AMERICA", ("brazil", "venezuela", "argentina", "colombia", "chile",
                   "peru", "bolivia", "ecuador", "haiti")),
    ("OCEANIA", ("australia", "new zealand", "pacific island", "fiji")),
    ("C_ASIA", ("kazakh", "uzbek", "turkmen", "kyrgyz", "tajik", "caucasus",
                "armenia", "azerbaijan", "georgia")),
)


def _score(text: str) -> float:
    low = text.lower()
    score = 0.12
    for weight, terms in _WEIGHTS:
        if any(t in low for t in terms):
            score += weight
    return clamp(score)


def region_from_text(text: str) -> str:
    """Best-effort region tag from free text. Shared with other text feeds."""
    low = text.lower()
    for region, terms in _GAZETTEER:
        if any(t in low for t in terms):
            return region
    return "GLOBAL"


_TAG = re.compile(r"<[^>]+>")


def _clean(text: str) -> str:
    """Some feeds ship markup inside <title>; strip it before it reaches a brief."""
    return " ".join(html.unescape(_TAG.sub(" ", text or "")).split())


def _ts(entry) -> float:
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            return float(timegm(parsed))
    return time.time()


def _image(entry) -> str | None:
    """First usable thumbnail on an entry.

    Roughly half of the configured outlets ship one (BBC, Guardian, Sky, ABC AU,
    France 24 do; NPR, DW, Euronews, Moscow Times do not), so the briefing has
    to render cards without a photo as the normal case, not the exception.
    """
    for field in ("media_thumbnail", "media_content"):
        for m in (entry.get(field) or []):
            url = m.get("url")
            if url:
                return url
    for link in (entry.get("links") or []):
        if link.get("rel") == "enclosure" and "image" in (link.get("type") or ""):
            return link.get("href")
    return None


@register("rss")
def collect() -> Batch:
    out: list[Event] = []
    errors: list[str] = []
    for feed_source in OUTLETS:
        name, url = feed_source.name, feed_source.url
        try:
            feed = feedparser.parse(url, agent=CONFIG.user_agent)
        except Exception as exc:  # one bad feed must not sink the rest
            errors.append(f"{name}: {exc}")
            continue
        if getattr(feed, "bozo", 0) and not feed.entries:
            errors.append(f"{name}: {getattr(feed, 'bozo_exception', 'parse error')}")
            continue
        for entry in feed.entries:
            title = _clean(entry.get("title") or "")
            if not title:
                continue
            summary = _clean(entry.get("summary", ""))[:300]
            blob = f"{title} {summary}"
            out.append(
                Event(
                    uid=stable_uid("rss", name, entry.get("id") or entry.get("link")
                                   or title),
                    ts=_ts(entry),
                    source="rss",
                    category="headline",
                    title=title,
                    severity=_score(blob),
                    region=region_from_text(blob),
                    url=entry.get("link"),
                    raw={"feed": name,
                         "outlet_country": feed_source.country,
                         "outlet_kind": feed_source.kind,
                         "outlet_region": feed_source.region,
                         "image": _image(entry)},
                )
            )
    if errors and not out:
        raise RuntimeError("; ".join(errors))
    return Batch(out, warnings=tuple(errors))
