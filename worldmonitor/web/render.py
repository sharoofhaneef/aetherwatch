"""Bake the snapshot into a single self-contained HTML page.

A served dashboard would mean a second long-running process, a port and a
service to manage. The poller already runs; it writes this file each cycle and
the page reloads itself, so the browser sees fresh data with nothing new
running. Everything is inlined — the page works from file:// with no network.
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import media
from ..config import CONFIG, Config
from ..snapshot import build
from ..store import Store
from ..tui import BOOT_LINES

_HERE = Path(__file__).parent
TEMPLATE = _HERE / "template.html"
COASTLINES = _HERE / "static" / "coastlines.json"
DASHBOARD_NAME = "dashboard.html"


def render(snapshot: dict, cfg: Config = CONFIG) -> str:
    html = TEMPLATE.read_text(encoding="utf-8")
    boot = [line for line, _delay in BOOT_LINES]
    # Photos live only in the baked page. The snapshot names cache keys; they
    # are resolved to inline data: URIs here, so the file:// page needs no
    # network and snapshot.json stays the size of a data contract.
    keys = [c.get("media_key")
            for c in (snapshot.get("briefing", {}).get("cards") or [])]
    return (
        html
        .replace("__SNAPSHOT__", json.dumps(snapshot, default=str))
        .replace("__COAST__", COASTLINES.read_text(encoding="utf-8"))
        .replace("__MEDIA__", json.dumps(media.data_uris(keys, cfg)))
        .replace("__BOOTLINES__", json.dumps(boot))
    )


def replay_name(known_at: float) -> str:
    """A replayed page gets its own filename, never dashboard.html.

    The poller re-bakes dashboard.html every cycle, so a replay written there
    would be silently replaced by live data within the minute — and, worse,
    would be indistinguishable from it until then.
    """
    import time as _time
    stamp = _time.strftime("%Y%m%dT%H%M%SZ", _time.gmtime(known_at))
    return f"dashboard-replay-{stamp}.html"


def bake(store: Store | None = None, cfg: Config = CONFIG,
         snapshot: dict | None = None, name: str | None = None) -> Path:
    """Write dashboard.html next to the snapshot. Returns the path."""
    if snapshot is None:
        snapshot = build(store or Store(cfg), cfg)
    cfg.ensure_dirs()
    if name is None:
        known_at = snapshot.get("known_at")
        name = replay_name(known_at) if known_at else DASHBOARD_NAME
    target = cfg.data_dir / name
    tmp = target.with_suffix(".html.tmp")
    tmp.write_text(render(snapshot, cfg), encoding="utf-8")
    tmp.replace(target)
    return target
