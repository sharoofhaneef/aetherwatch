"""Collector plumbing: shared HTTP and the collector registry.

A collector is a callable returning a list[Event]. It may raise; the daemon
records the failure against that collector and continues with the rest.
"""

from __future__ import annotations

from typing import Callable, Iterable

import httpx

from ..config import CONFIG
from ..model import Event

Collector = Callable[[], list[Event]]
_REGISTRY: dict[str, Collector] = {}


def register(name: str) -> Callable[[Collector], Collector]:
    def deco(fn: Collector) -> Collector:
        _REGISTRY[name] = fn
        fn.collector_name = name  # type: ignore[attr-defined]
        return fn

    return deco


def registry() -> dict[str, Collector]:
    return dict(_REGISTRY)


def http_get(url: str, *, as_json: bool = False, timeout: float | None = None):
    """GET with the project user-agent. Raises on non-2xx."""
    with httpx.Client(
        timeout=timeout or CONFIG.http_timeout_s,
        follow_redirects=True,
        headers={"User-Agent": CONFIG.user_agent},
    ) as client:
        r = client.get(url)
        r.raise_for_status()
        return r.json() if as_json else r


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def load_all() -> None:
    """Import every collector module so the registry is populated."""
    from . import (gdelt, usgs, eonet, swpc, rss, iss, markets,  # noqa: F401
                   gdacs, polymarket)


def dedupe(events: Iterable[Event]) -> list[Event]:
    seen: dict[str, Event] = {}
    for e in events:
        seen.setdefault(e.uid, e)
    return list(seen.values())
