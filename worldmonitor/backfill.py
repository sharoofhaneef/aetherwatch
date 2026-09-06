"""History bootstrap.

A monitor with an hour of data cannot forecast. GDELT publishes every past
15-minute slice as a static file and USGS publishes a 30-day quake feed, so a
useful baseline is one download away rather than two days of waiting.
"""

from __future__ import annotations

import time
from typing import Callable

from .collectors import gdelt, usgs
from .config import CONFIG, Config
from .store import Store


def backfill_gdelt(store: Store, hours: int = 24,
                   log: Callable[[str], None] = print,
                   pause_s: float = 0.4) -> int:
    stamps = gdelt.slice_stamps(hours)
    total = 0
    for i, stamp in enumerate(stamps, 1):
        key = f"gdelt:{stamp}"
        if store.have_slice(key):
            continue
        try:
            events = gdelt.fetch_slice(stamp)
        except Exception as exc:
            log(f"  slice {stamp} skipped: {type(exc).__name__}: {exc}")
            continue
        new = store.insert_events(events)
        # The stamp is the slice's own instant; retention keys on it, not on
        # when this download happened.
        store.mark_slice(key, gdelt._slice_ts(stamp))
        total += new
        log(f"  [{i}/{len(stamps)}] {stamp}: {len(events)} parsed, {new} new")
        time.sleep(pause_s)   # be a polite client of a free static endpoint
    return total


def backfill_usgs(store: Store, log: Callable[[str], None] = print) -> int:
    events = usgs.backfill_month()
    new = store.insert_events(events)
    log(f"  usgs 30-day M2.5+: {len(events)} parsed, {new} new")
    return new


def run(hours: int = 24, cfg: Config = CONFIG,
        log: Callable[[str], None] = print) -> dict[str, int]:
    store = Store(cfg)
    log(f"backfill: GDELT {hours}h ({hours * 4} slices) + USGS 30d")
    counts = {
        "usgs": backfill_usgs(store, log),
        "gdelt": backfill_gdelt(store, hours, log),
    }
    log(f"backfill complete: {sum(counts.values())} new events")
    return counts
