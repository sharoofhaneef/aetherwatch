"""Poll loop. One collector failing never stops the sweep."""

from __future__ import annotations

import time
import traceback
from typing import Callable

from . import digest as digest_mod
from . import media
from .collectors.base import as_batch, load_all, registry
from .config import CONFIG, Config
from .snapshot import build as build_snapshot, write as write_snapshot
from .web import bake as bake_dashboard
from .store import Store
from .source_registry import record_run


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
                batch = as_batch(fn())
                new = self.store.insert_events(batch.events)
                # Registry before values, so a series_id in `observations`
                # always has an entry describing what it means.
                self.store.register_series(batch.series)
                appended = self.store.insert_observations(batch.observations)
                self.store.record_collector(name, True, new)
                record_run(self.store, name, ok=True,
                           fetched=len(batch.events)+len(batch.observations),
                           new_rows=new+appended,
                           latest_ts=max([e.ts for e in batch.events]+[o.ts for o in batch.observations], default=None),
                           error='; '.join(batch.warnings) or None,
                           present_uids=[e.uid for e in batch.events])
                results[name] = new
                detail = f"{len(batch.events)} fetched, {new} new"
                if batch.observations:
                    detail += (f", {appended}/{len(batch.observations)}"
                               f" observations appended")
                self.log(f"collector {name}: {detail}")
                # After the insert and after the success is recorded, both
                # deliberately. A marker written first could outlive events that
                # never landed; a marker that fails to write must not make a
                # collection that did land look like a failure. Missing a marker
                # costs one re-fetch, and inserts dedupe on uid.
                for key, slice_ts in batch.slices:
                    try:
                        self.store.mark_slice(key, slice_ts)
                    except Exception as exc:
                        self.log(f"slice marker {key} not recorded:"
                                 f" {type(exc).__name__}: {exc}")
            except Exception as exc:
                detail = f"{type(exc).__name__}: {exc}"
                self.store.record_collector(name, False, 0, detail)
                record_run(self.store, name, ok=False, fetched=0, error=detail)
                results[name] = -1
                self.log(f"collector {name} FAILED: {detail}")
                self.log(traceback.format_exc(limit=2))
        return results

    def tick(self) -> dict[str, int]:
        results = self.sweep()
        # Separately guarded: a failure indexing or publishing intelligence used to
        # skip the workstation worker silently, which is how ws_worker_runs can stay
        # empty while the tick reports success.
        try:
            from .intelligence import bootstrap, publish
            bootstrap(self.store)
            publish(self.store)
        except Exception as exc:
            self.log(f"intelligence update failed: {type(exc).__name__}: {exc}")
        try:
            from .workstation import maintenance
            maintenance(self.store)
        except Exception as exc:
            self.log(f"workstation maintenance failed: {type(exc).__name__}: {exc}")
        # Ahead of the snapshot, so a thumbnail cached this cycle is one the
        # briefing can key on now instead of a minute later. Bounded per sweep
        # and never fatal: a briefing card without a photo is the normal case,
        # not a failure.
        try:
            media.harvest(self.store, self.cfg, log=self.log)
        except Exception as exc:
            self.log(f"media harvest failed: {type(exc).__name__}: {exc}")
        # One analysis per tick. Publishing and baking used to build the snapshot
        # independently, running the whole analyzer twice every 60 seconds.
        doc = build_snapshot(self.store, self.cfg)
        write_snapshot(self.store, self.cfg, doc=doc)
        # The agent-sized reduction of what was just published. Best-effort and
        # never fatal, like the dashboard bake: the snapshot is the contract,
        # and a consumer that cannot read the digest still has that.
        try:
            digest_mod.write(self.cfg)
        except Exception as exc:
            self.log(f"digest write failed: {type(exc).__name__}: {exc}")
        try:
            # After write_snapshot, so the baked page carries case_delivery_id.
            bake_dashboard(self.store, self.cfg, snapshot=doc)
        except Exception as exc:   # a broken page must never stop collection
            self.log(f"dashboard bake failed: {type(exc).__name__}: {exc}")
        now = time.time()
        if now - self._last_prune > 6 * 3600:
            removed = self.store.prune()
            self._last_prune = now
            if removed:
                self.log(f"retention: pruned {removed} events")
            # Cached thumbnails outlive nothing: the briefing only ever shows
            # the last few hours of wire, so anything older is dead weight.
            dropped = media.prune(self.cfg)
            if dropped:
                self.log(f"retention: dropped {dropped} cached thumbnails")
        return results

    def run(self, cycles: int | None = None, stop_event=None) -> None:
        self.log(f"daemon start — collectors: {', '.join(sorted(self.collectors))}")
        from .workstation import maintenance
        maintenance(self.store)
        count = 0
        while cycles is None or count < cycles:
            if stop_event is not None and stop_event.is_set():
                break
            started = time.time()
            self.tick()
            count += 1
            if cycles is not None and count >= cycles:
                break
            sleep_for = max(1.0, self.cfg.poll_interval_s - (time.time() - started))
            if stop_event is not None:
                stop_event.wait(sleep_for)
            else:
                time.sleep(sleep_for)
