"""Terminal display. Theatrics live here and nowhere else.

Nothing in this module computes an intelligence value — it renders the snapshot
the analyzer produced. If a number looks dramatic on screen it is because the
data said so.
"""

from __future__ import annotations

import math
import random
import time
from datetime import datetime, timezone

from rich.align import Align
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import CALLSIGN, __version__
from .config import CONFIG, Config
from .snapshot import read as read_snapshot
from .store import Store
from .worldmap import base_grid, project

BANNER = r"""
 ▄▀█ █▀▀ ▀█▀ █░█ █▀▀ █▀█ █░█░█ ▄▀█ ▀█▀ █▀▀ █░█
 █▀█ ██▄ ░█░ █▀█ ██▄ █▀▄ ▀▄▀▄▀ █▀█ ░█░ █▄▄ █▀█
"""

BAND_STYLE = {
    "NOMINAL": "bright_green",
    "ELEVATED": "yellow",
    "HIGH": "orange1",
    "SEVERE": "red",
    "CRITICAL": "bright_red blink",
}

CATEGORY_STYLE = {
    "conflict": "bright_red",
    "protest": "orange1",
    "seismic": "bright_magenta",
    "volcano": "red",
    "wildfire": "dark_orange",
    "storm": "bright_cyan",
    "flood": "blue",
    "hazard": "cyan",
    "space_weather": "bright_yellow",
    "headline": "white",
    "market": "green",
    "diplomacy": "grey62",
    "cooperation": "green4",
    "orbital": "bright_blue",
}

MARKS = ("·", "•", "◆", "▲", "✱")

BOOT_LINES = (
    ("initialising signal bus", 0.10),
    ("mounting event store", 0.10),
    ("negotiating upstream feeds", 0.18),
    ("GDELT global event stream ......... LINK", 0.12),
    ("USGS seismic array ................ LINK", 0.08),
    ("NASA EONET natural hazards ........ LINK", 0.08),
    ("NOAA SWPC heliophysics ............ LINK", 0.08),
    ("newswire aggregation .............. LINK", 0.08),
    ("orbital telemetry (ISS) ........... LINK", 0.08),
    ("market risk proxy ................. LINK", 0.08),
    ("loading regional priors", 0.12),
    ("computing baselines", 0.20),
    ("AETHERWATCH ONLINE", 0.25),
)


def boot(console: Console, fast: bool = False) -> None:
    console.clear()
    console.print(Text(BANNER, style="bold bright_cyan"))
    console.print(
        Text(f"  global signal monitor  v{__version__}   //   sentinel data layer",
             style="grey62"))
    console.print()
    for line, delay in BOOT_LINES:
        ok = line.endswith("LINK")
        style = "bright_green" if ok else "grey70"
        if line == "AETHERWATCH ONLINE":
            style = "bold bright_green"
        console.print(Text(f"  [{_stamp()}] {line}", style=style))
        if not fast:
            time.sleep(delay)
    console.print()


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def _sparkline(values: list[float]) -> str:
    blocks = "▁▂▃▄▅▆▇█"
    if not values:
        return ""
    hi = max(values) or 1.0
    return "".join(blocks[min(7, int(v / hi * 7))] for v in values)


def _render_map(snapshot: dict, width: int, height: int) -> Text:
    grid = base_grid(width, height)
    styles: dict[tuple[int, int], str] = {}
    events = snapshot.get("map_points") or snapshot.get("top_events_1h") or []
    for ev in events:                    # pre-sorted ascending: worst drawn last
        lat, lon = ev.get("lat"), ev.get("lon")
        if lat is None or lon is None:
            continue
        col, row = project(float(lat), float(lon), width, height)
        mark = MARKS[min(len(MARKS) - 1, int(float(ev.get("severity", 0)) * 5))]
        grid[row][col] = mark
        styles[(row, col)] = CATEGORY_STYLE.get(ev.get("category", ""), "white")
    orbital = snapshot.get("orbital")
    if orbital and orbital.get("lat") is not None:
        col, row = project(float(orbital["lat"]), float(orbital["lon"]), width, height)
        grid[row][col] = "⊕"
        styles[(row, col)] = "bold bright_blue"

    out = Text()
    for r, line in enumerate(grid):
        for c, ch in enumerate(line):
            style = styles.get((r, c))
            out.append(ch, style=style or ("grey35" if ch == "·" else None))
        out.append("\n")
    return out


def _header(snapshot: dict) -> Panel:
    posture = snapshot.get("posture", {})
    level = posture.get("level", "UNKNOWN")
    index = posture.get("index", 0.0)
    style = BAND_STYLE.get(level, "white")
    filled = int(index / 100 * 32)
    gauge = Text("█" * filled, style=style) + Text("░" * (32 - filled), style="grey30")

    left = Text.assemble(
        (f"{CALLSIGN} ", "bold bright_cyan"),
        (f"v{__version__}  ", "grey50"),
        (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"), "white"),
    )
    mid = Text.assemble(("POSTURE ", "grey62"), (f"{index:5.1f} ", "bold " + style),
                        (level, "bold " + style), ("  ", ""))
    right = Text()
    if posture.get("learning_mode"):
        right = Text(" LEARNING MODE ", style="black on yellow")

    grid = Table.grid(expand=True)
    grid.add_column(justify="left")
    grid.add_column(justify="center")
    grid.add_column(justify="right")
    grid.add_row(left, Group(mid, gauge), right)
    return Panel(grid, border_style=style, padding=(0, 1))


def _hotspots(snapshot: dict) -> Panel:
    table = Table(expand=True, box=None, pad_edge=False, show_edge=False)
    # Fixed widths on the numbers, flex on the driver text: rich drops whole
    # columns when a narrow pane runs out of room, and the score is the point.
    table.add_column("REGION", style="bold", no_wrap=True, width=12)
    table.add_column("SCORE", justify="right", width=5)
    table.add_column("BAND", no_wrap=True, width=8)
    table.add_column("24H", justify="right", width=4)
    table.add_column("DRIVER", overflow="ellipsis", no_wrap=True, ratio=1,
                     min_width=6)
    for h in snapshot.get("hotspots", [])[:8]:
        band = h.get("band", "NOMINAL")
        style = BAND_STYLE.get(band, "white")
        trend = h.get("trend_24h", 0.0)
        arrow = "▲" if trend > 0 else "▼" if trend < 0 else "—"
        trend_style = "red" if trend > 0 else "green" if trend < 0 else "grey50"
        drivers = h.get("drivers") or []
        driver = (f"{drivers[0]['category']} z{drivers[0]['z']:+.1f}"
                  if drivers else "—")
        table.add_row(
            h.get("region", "?").replace("_", " "),
            f"{h.get('combined', 0):.1f}",
            Text(band, style=style),
            Text(f"{arrow}{abs(trend):.0f}", style=trend_style),
            Text(driver, style="grey62"),
        )
    return Panel(table, title="[bold]REGIONAL POSTURE[/]",
                 subtitle="prior-blended", border_style="cyan")


def _signals(snapshot: dict) -> Panel:
    rows = Table(expand=True, box=None, show_edge=False, pad_edge=False)
    rows.add_column("ANOMALY", overflow="ellipsis", no_wrap=True)
    rows.add_column("Z", justify="right")
    rows.add_column("BASE", justify="right")
    anomalies = snapshot.get("anomalies", [])
    for a in anomalies[:6]:
        style = "bright_red" if a["direction"] == "spike" else "bright_blue"
        rows.add_row(
            Text(f"{a['direction'].upper()} {a['region'].replace('_',' ')}/"
                 f"{a['category']}", style=style),
            f"{a['z']:+.1f}",
            f"{a['baseline_confidence']:.2f}",
        )
    if not anomalies:
        rows.add_row(Text("no deviation beyond 2σ", style="grey50"), "", "")

    fc = Table(expand=True, box=None, show_edge=False, pad_edge=False)
    fc.add_column("FORECAST +15m", overflow="ellipsis", no_wrap=True)
    fc.add_column("EXP", justify="right")
    fc.add_column("CONF", justify="right")
    forecasts = snapshot.get("forecasts", [])
    for f in forecasts[:6]:
        arrow = {"rising": "▲", "falling": "▼"}.get(f.get("direction", ""), "—")
        fc.add_row(
            Text(f"{arrow} {f['region'].replace('_',' ')}/{f['category']}",
                 style="grey85"),
            f"{f['expected']:.1f}",
            f"{f['confidence']:.2f}",
        )
    if not forecasts:
        fc.add_row(Text("insufficient history for any forecast", style="yellow"),
                   "", "")
    return Panel(Group(rows, Text(""), fc), title="[bold]SIGNALS[/]",
                 border_style="magenta")


def _ticker(snapshot: dict, offset: int) -> Panel:
    events = snapshot.get("top_events_1h") or []
    body = Text()
    if not events:
        body.append("awaiting first sweep…", style="grey50")
    for ev in events[offset:offset + 5]:
        style = CATEGORY_STYLE.get(ev.get("category", ""), "white")
        sev = float(ev.get("severity", 0))
        bar = "▮" * max(1, int(sev * 8))
        body.append(f"{bar:<8} ", style=style)
        body.append(f"{ev.get('region','?').replace('_',' '):<12} ", style="grey62")
        body.append(ev.get("title", "")[:96], style="white")
        body.append("\n")
    return Panel(body, title="[bold]LIVE FEED[/]", border_style="grey42")


def _status(snapshot: dict, store: Store | None) -> Panel:
    cov = snapshot.get("coverage", {})
    parts = Text()
    parts.append(f"events {cov.get('events_total', 0):,}  ", style="white")
    parts.append(f"history {cov.get('history_span_hours', 0):.1f}h  ", style="grey70")
    for c in cov.get("collectors", []):
        ok = c.get("last_error") is None
        parts.append(f"{c['name']}", style="bright_green" if ok else "bright_red")
        parts.append(f":{c.get('last_count', 0)} ", style="grey50")
    age = time.time() - snapshot.get("generated_at", 0)
    parts.append(f" snapshot {age:.0f}s old", style="grey50" if age < 180 else "yellow")
    return Panel(parts, border_style="grey30", padding=(0, 1))


def build_layout(snapshot: dict, offset: int, store: Store | None,
                 map_w: int, map_h: int) -> Layout:
    root = Layout()
    root.split_column(
        Layout(_header(snapshot), name="header", size=4),
        Layout(name="body", ratio=1),
        Layout(_ticker(snapshot, offset), name="ticker", size=7),
        Layout(_status(snapshot, store), name="status", size=3),
    )
    root["body"].split_row(
        Layout(Panel(Align.center(_render_map(snapshot, map_w, map_h)),
                     title="[bold]GLOBAL EVENT PLOT[/]",
                     subtitle="marks scale with severity  ⊕ = ISS",
                     border_style="blue"), name="map", ratio=2),
        Layout(name="side", ratio=1),
    )
    root["side"].split_column(
        Layout(_hotspots(snapshot), name="hotspots"),
        Layout(_signals(snapshot), name="signals"),
    )
    return root


def run_dashboard(cfg: Config = CONFIG, refresh_s: float = 1.0,
                  skip_boot: bool = False, duration_s: float | None = None) -> None:
    console = Console()
    if not skip_boot:
        boot(console)
    store = Store(cfg)
    offset = 0
    started = time.time()
    map_w = max(48, min(96, console.width - 46))
    map_h = max(14, min(26, console.height - 18))
    with Live(console=console, screen=True, refresh_per_second=4) as live:
        while True:
            snapshot = read_snapshot(cfg) or {"posture": {}, "coverage": {}}
            live.update(build_layout(snapshot, offset, store, map_w, map_h))
            events = snapshot.get("top_events_1h") or []
            offset = (offset + 5) % max(1, len(events)) if len(events) > 5 else 0
            if duration_s is not None and time.time() - started > duration_s:
                return
            time.sleep(refresh_s)
