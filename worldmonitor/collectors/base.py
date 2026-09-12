"""Collector plumbing: shared HTTP and the collector registry.

A collector is a callable returning a list[Event], or a Batch when it also has
chunk markers to report. It may raise; the daemon records the failure against
that collector and continues with the rest.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Union

import httpx

from ..config import CONFIG
from ..model import Event, Observation, Series


@dataclass(frozen=True)
class Batch:
    """What one collector run produced.

    Most collectors just return a `list[Event]` and always will. A collector
    that reads a discrete, addressable chunk of a source — GDELT publishes a
    numbered export every 15 minutes — can also name the chunks it covered, so
    the caller can record them in the store *after* the events are committed.

    The ordering matters and is the reason this is not done inside the
    collector: a marker written before the insert would survive events that
    never landed, and a later backfill would skip that window as already
    fetched. That is the failure the marker retention fix was about.
    """

    events: list[Event]
    # (marker key, the instant the chunk covers) — the second is what retention
    # keys on, since a chunk downloaded today can describe a moment weeks back.
    slices: tuple[tuple[str, float | None], ...] = field(default=())
    # Continuous measurements — prices, implied probabilities, rates. These go
    # to the observations table, not to events: the series is the data, and
    # event dedupe semantics would destroy the time dimension. Tuples, because
    # a frozen dataclass cannot take a mutable default.
    observations: tuple[Observation, ...] = field(default=())
    series: tuple[Series, ...] = field(default=())
    warnings: tuple[str, ...] = field(default=())


Collector = Callable[[], Union[list[Event], Batch]]
_REGISTRY: dict[str, Collector] = {}


def as_batch(value: list[Event] | Batch) -> Batch:
    """Normalize either collector return shape. Cheap, so call it everywhere."""
    return value if isinstance(value, Batch) else Batch(list(value))


def register(name: str) -> Callable[[Collector], Collector]:
    def deco(fn: Collector) -> Collector:
        _REGISTRY[name] = fn
        fn.collector_name = name  # type: ignore[attr-defined]
        return fn

    return deco


def registry() -> dict[str, Collector]:
    return dict(_REGISTRY)


def http_get(url: str, *, as_json: bool = False, timeout: float | None = None,
             retries: int = 0):
    """GET with the project user-agent. Raises on non-2xx.

    `retries` re-attempts a *transport* failure only — a stalled read, or a
    server that hangs up mid-response, on an endpoint that is otherwise
    healthy. HTTPStatusError is not a TransportError, so a status code
    is never retried: a 404 or a 500 is an answer, and hammering a free public
    service for it would be rude as well as useless. Collectors opt in, because
    the tradeoff is theirs: a retry costs the sweep a few seconds of latency to
    rescue a run, which is only worth it where stalls are known to be transient.
    """
    for attempt in range(retries + 1):
        try:
            with httpx.Client(
                timeout=timeout or CONFIG.http_timeout_s,
                follow_redirects=True,
                headers={"User-Agent": CONFIG.user_agent},
            ) as client:
                r = client.get(url)
                r.raise_for_status()
                return r.json() if as_json else r
        except httpx.TransportError:
            if attempt == retries:
                raise
            # A fresh connection is the point; the pause just avoids retrying
            # into the same stall.
            time.sleep(1.0 * (attempt + 1))


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def load_all() -> None:
    """Import every collector module so the registry is populated."""
    from . import (gdelt, usgs, eonet, swpc, rss, iss, markets,  # noqa: F401
                   gdacs, polymarket, uk)


def dedupe(events: Iterable[Event]) -> list[Event]:
    seen: dict[str, Event] = {}
    for e in events:
        seen.setdefault(e.uid, e)
    return list(seen.values())
