"""Poll loop. One collector failing never stops the sweep."""

from __future__ import annotations

import time
import traceback
from typing import Callable

from .collectors.base import load_all, registry
from .config import CONFIG, Config
from .snapshot import build as build_snapshot, write as write_snapshot
from .web import bake as bake_dashboard
from .store import Store


class Daemon:
    def __init__(self, cfg: Config = CONFIG, log: Callable[[str], None] = print) -> None:
        self.cfg = cfg
        self.store = Store(cfg)
        self.log = log
        load_all()
        self.collectors = {
            name: fn for name, fn in registry().items()
            if name in cfg.enabled_collectors
        }
        self._next_run: dict[str, float] = {n: 0.0 for n in self.collectors}
        self._last_prune = 0.0

    def sweep(self, force: bool = False) -> dict[str, int]:
        """Run every collector whose interval has elapsed. Returns new-row counts."""
        now = time.time()
        results: dict[str, int] = {}
        for name, fn in self.collectors.items():
            if not force and now < self._next_run.get(name, 0.0):
                continue
            interval = self.cfg.collector_intervals_s.get(name, 600)
            self._next_run[name] = now + interval
            try:
                events = fn()
                new = self.store.insert_events(events)
                self.store.record_collector(name, True, new)
                results[name] = new
                self.log(f"collector {name}: {len(events)} fetched, {new} new")
            except Exception as exc:
                detail = f"{type(exc).__name__}: {exc}"
                self.store.record_collector(name, False, 0, detail)
                results[name] = -1
                self.log(f"collector {name} FAILED: {detail}")
                self.log(traceback.format_exc(limit=2))
        return results

    def tick(self) -> dict[str, int]:
        results = self.sweep()
        write_snapshot(self.store, self.cfg)
        try:
            bake_dashboard(self.store, self.cfg)
        except Exception as exc:   # a broken page must never stop collection
            self.log(f"dashboard bake failed: {type(exc).__name__}: {exc}")
        now = time.time()
        if now - self._last_prune > 6 * 3600:
            removed = self.store.prune()
            self._last_prune = now
            if removed:
                self.log(f"retention: pruned {removed} events")
        return results

    def run(self, cycles: int | None = None) -> None:
        self.log(f"daemon start — collectors: {', '.join(sorted(self.collectors))}")
        count = 0
        while cycles is None or count < cycles:
            started = time.time()
            self.tick()
            count += 1
            if cycles is not None and count >= cycles:
                break
            sleep_for = max(1.0, self.cfg.poll_interval_s - (time.time() - started))
            time.sleep(sleep_for)
