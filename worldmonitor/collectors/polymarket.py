"""Polymarket — prediction-market odds on named future events.

Value here is leading indication: a market reprices before a wire story exists.
Only geopolitically-framed markets are kept; sports and celebrity markets carry
no signal for this monitor. The probability is the traders' number, not ours.
"""

from __future__ import annotations

import json
import time

from ..model import Event, stable_uid
from .base import http_get, register
from .rss import region_from_text

URL = (
    "https://gamma-api.polymarket.com/markets"
    "?closed=false&limit=120&order=volume24hr&ascending=false"
)

# Sports and esports markets share vocabulary with geopolitics ("Counter-Strike",
# "Fed", "rate"), so matched questions are screened against this list.
_EXCLUDE = (
    "counter-strike", "bo3", "bo5", "nba", "nfl", "nhl", "mlb", "ufc", "wwe",
    "premier league", "la liga", "serie a", "champions league", "world cup",
    "grand prix", "esports", "vs.", " vs ", "super bowl", "olympic",
    "rotten tomatoes", "box office", "grammy", "oscar", "album",
)

_KEYWORDS = (
    "war", "ceasefire", "airstrike", "air strike", "invade", "invasion", "nuclear", "missile",
    "sanction", "coup", "election", "president", "nato", "troops", "military",
    "hostage", "treaty", "peace deal", "annex", "blockade", "tariff",
    "government shutdown", "recession", "rate cut", "interest rate",
    "impeach", "referendum",
)


def _prob(raw: str | list | None) -> float | None:
    if raw is None:
        return None
    try:
        prices = json.loads(raw) if isinstance(raw, str) else raw
        return float(prices[0])
    except (ValueError, TypeError, IndexError):
        return None


@register("polymarket")
def collect() -> list[Event]:
    doc = http_get(URL, as_json=True)
    now = time.time()
    hour = int(now // 3600) * 3600
    out: list[Event] = []
    for m in doc if isinstance(doc, list) else []:
        question = (m.get("question") or "").strip()
        low = question.lower()
        if not question or not any(k in low for k in _KEYWORDS):
            continue
        if any(x in low for x in _EXCLUDE):
            continue
        prob = _prob(m.get("outcomePrices"))
        if prob is None or not (0.02 <= prob <= 0.98):
            continue   # settled or near-settled markets carry no information
        out.append(
            Event(
                uid=stable_uid("polymarket", m.get("id"), hour),
                ts=float(hour),
                source="polymarket",
                category="market",
                title=f"[{prob:.0%}] {question}",
                # Severity is the market's own probability — an uncertainty
                # reading, not our judgement of how bad the outcome would be.
                severity=prob,
                region=region_from_text(question),
                url=f"https://polymarket.com/market/{m.get('slug', '')}",
                raw={"probability": prob, "question": question,
                     "liquidity": m.get("liquidity"),
                     "end_date": m.get("endDate")},
            )
        )
    return out
