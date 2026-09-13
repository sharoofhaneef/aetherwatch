"""Local research API.

The baked dashboard stays a static file — glanceable, no process. Interactive
querying cannot be baked, so this serves the research engine over HTTP, bound
to loopback only. Reads go straight at SQLite; WAL means the poller keeps
writing underneath without blocking.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import CALLSIGN, __version__, media
from .dossier import entity_dossier, situation_dossier
from .config import CONFIG
from .research import (compare, corroboration, entity_profile, framing,
                       lead_lag, search, series, spikes)
from .replay import ReplayRefused, build_replayed_snapshot, feasibility, parse_instant
from .snapshot import read as read_snapshot
from .sources import OUTLETS
from .store import Store

CONSOLE = Path(__file__).parent / "web" / "console.html"

app = FastAPI(title=f"{CALLSIGN} research API", version=__version__)
app.mount("/preview", StaticFiles(directory=CONSOLE.parent / "prototype", html=True),
          name="story-preview")

Days = Annotated[float, Query(gt=0, le=90, allow_inf_nan=False)]
Hours = Annotated[float, Query(gt=0, le=2160, allow_inf_nan=False)]
BucketHours = Annotated[float, Query(ge=0.25, le=24, allow_inf_nan=False)]
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store(CONFIG)
    return _store


@app.get("/", response_class=HTMLResponse)
def console() -> str:
    return (CONSOLE.parent / 'intelligence' / 'index.html').read_text(encoding='utf-8')


@app.get('/research', response_class=HTMLResponse)
def research_console() -> str:
    return CONSOLE.read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict:
    t = store().totals()
    return {"callsign": CALLSIGN, "version": __version__,
            "events": t["events"], "by_source": t["by_source"]}


@app.get("/api/sources")
def sources() -> dict:
    return {"outlets": [o._asdict() for o in OUTLETS]}


@app.get("/api/snapshot")
def snapshot(at: str | None = None, force: bool = False) -> dict:
    """The published document, or a replay of it as of `at`.

    Without `at` this serves the file the poller wrote — that document is the
    contract and is not recomputed here. With `at` it recomputes as of that
    instant, and refuses with 409 when the corpus cannot support the replay
    rather than returning a confident-looking fake lull.
    """
    if at is None:
        doc = read_snapshot(CONFIG)
        if doc is None:
            raise HTTPException(503, "no snapshot yet")
        return doc
    try:
        return build_replayed_snapshot(store(), CONFIG, parse_instant(at), force=force)
    except ReplayRefused as exc:
        raise HTTPException(409, {"error": "replay refused",
                                  "replay": exc.feasibility}) from exc
    except ValueError as exc:
        raise HTTPException(400, f"bad instant {at!r}: {exc}") from exc


@app.get("/api/replay")
def api_replay(at: str | None = None) -> dict:
    """Whether a replay to `at` is supportable, per source. Never refuses."""
    try:
        return feasibility(store(), CONFIG, parse_instant(at) if at else None)
    except ValueError as exc:
        raise HTTPException(400, f"bad instant {at!r}: {exc}") from exc


@app.get("/api/digest")
def digest() -> dict:
    """The sentinel-sized rendering of the snapshot, served as parsed JSON.

    Sentinel must reach this route rather than `read_file` the raw document:
    `digest.json` is ~4.9 KB, Sentinel's `read_file` caps at 3,000 chars, and
    `text` is the last key written (digest.py). Handing the whole file to that
    tool truncates away exactly `text` and `case_briefing` — inverting the
    intent the cap exists to serve.
    """
    path = CONFIG.digest_path
    if not path.exists():
        raise HTTPException(503, "no digest yet")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(503, f"digest unreadable: {exc}") from exc


@app.get("/api/event/{uid}")
def api_event(uid: str, at: str | None = None) -> dict:
    """The evidence behind one plotted point.

    `map_points` carries a uid and nothing else of the record, because inlining
    500 titles and urls would roughly triple the largest block in a document
    polled every 60 seconds. So a point resolves here when it is opened, which
    is the only time the evidence is needed.

    The uid is validated as hex rather than passed through: it arrives from a
    document, and a document is not a trusted source of identifiers. `at` is
    accepted so a point opened from a replayed snapshot resolves against what
    the installation had collected by that instant, not against everything it
    knows now.
    """
    if not re.fullmatch(r"[0-9a-f]{16}", uid):
        raise HTTPException(404, "not an event id")
    known_at = None
    if at is not None:
        try:
            known_at = parse_instant(at)
        except ValueError as exc:
            raise HTTPException(400, f"bad instant {at!r}: {exc}") from exc
    row = store().event(uid, known_at=known_at)
    if row is None:
        # Distinct from a malformed id: this one is well-formed and simply not
        # held -- aged out of the corpus, or not yet collected at `at`.
        raise HTTPException(404, "no event with that id")
    return row


@app.get("/media/{key}")
def thumbnail(key: str) -> FileResponse:
    """One cached publisher thumbnail, by the key the briefing already carries.

    The baked dashboard inlines these as data: URIs because it opens from
    file:// with no network. A served surface should not pay that cost, so it
    fetches them here instead. The key is validated as hex rather than joined
    onto a path: a cache key arrives from a document, and a document is not a
    trusted source of filenames.
    """
    if not re.fullmatch(r"[0-9a-f]{16}", key):
        raise HTTPException(404, "not a cache key")
    path = media.cache_path(key, CONFIG)
    if not path.exists():
        raise HTTPException(404, "not cached")
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/search")
def api_search(q: str = "", days: Days = 7.0, entity: str | None = None,
               source: list[str] | None = Query(None),
               region: list[str] | None = Query(None),
               category: list[str] | None = Query(None),
               limit: Annotated[int, Query(ge=1, le=500)] = 60) -> dict:
    return search(store(), q, days=days, sources=source, regions=region,
                  categories=category, entity=entity, limit=limit)


@app.get("/api/entity/{name}")
def api_entity(name: str, days: Days = 7.0) -> dict:
    return entity_profile(store(), name, days=days)


@app.get("/api/corroboration/{name}")
def api_corroboration(name: str, hours: Hours = 24.0) -> dict:
    return corroboration(store(), name, hours=hours)


@app.get("/api/framing/{name}")
def api_framing(name: str, days: Days = 7.0,
                axis: str = "outlet_kind") -> dict:
    return framing(store(), name, days=days, axis=axis)


@app.get("/api/compare")
def api_compare(a: str, b: str, days: Days = 7.0) -> dict:
    return compare(store(), a, b, days=days)


@app.get("/api/escalation")
def api_escalation(at: str | None = None) -> dict:
    """The escalation axis, live or as of `at`.

    Unlike /api/snapshot this is not gated: it is a single block a caller asked
    for by name, and it publishes `known_at` so a replay is self-describing.
    Callers wanting the gate should ask /api/replay first.
    """
    from .escalation import analyze_escalation
    try:
        known_at = parse_instant(at) if at else None
    except ValueError as exc:
        raise HTTPException(400, f"bad instant {at!r}: {exc}") from exc
    return analyze_escalation(store(), CONFIG, now=known_at, known_at=known_at)


@app.get("/api/spikes")
def api_spikes(hours: Hours = 24.0, baseline_days: Days = 7.0,
               kind: str = "country") -> dict:
    return spikes(store(), hours=hours, baseline_days=baseline_days, kind=kind)


@app.get("/api/series")
def api_series(entity: str | None = None, category: str | None = None,
               region: str | None = None, source: str | None = None,
               days: Days = 7.0, bucket_hours: BucketHours = 1.0) -> dict:
    data = series(store(), entity=entity, category=category, region=region,
                  source=source, days=days, bucket_hours=bucket_hours)
    return {"points": [{"ts": t, "count": c} for t, c in data],
            "samples": sum(1 for _, c in data if c)}


@app.get("/api/leadlag")
def api_leadlag(a: str, b: str, days: Days = 7.0, bucket_hours: BucketHours = 1.0,
                max_lag: Annotated[int, Query(ge=0, le=168)] = 12) -> dict:
    def parse(spec: str) -> dict:
        out = {}
        for part in spec.split(","):
            if "=" in part:
                k, v = part.split("=", 1)
                if k.strip() in ("entity", "category", "region", "source"):
                    out[k.strip()] = v.strip()
        return out

    return lead_lag(store(), parse(a), parse(b), days=days,
                    bucket_hours=bucket_hours, max_lag=max_lag)


# `/api/brief` is the name this shipped under and stays registered; the console
# and any script written against it keep working.
@app.get("/api/dossier", response_class=PlainTextResponse)
@app.get("/api/brief", response_class=PlainTextResponse)
def api_dossier(entity: str | None = None, days: Days = 2.0) -> str:
    return (entity_dossier(store(), entity, days=days) if entity
            else situation_dossier(store(), days=days, cfg=CONFIG))


def _warm_up(stop, collect: bool) -> None:
    """Index, publish and run workstation maintenance, then collect if asked.

    Everything here used to run before `uvicorn.run`, which meant the port did
    not open until it finished. On a corpus with a collection backlog that was
    measured at over fifteen minutes of solid CPU in `maintenance` alone, with
    no output: the application was simply unreachable and silent, and looked
    hung rather than busy.

    It stays one thread, in the original order, so there is still exactly one
    background writer against SQLite at a time - the collector starting while
    maintenance was mid-write would be a new kind of contention, not a fix. Each
    phase says how long it took, because an invisible wait is what made this
    hard to diagnose in the first place.
    """
    from .intelligence import bootstrap, publish
    from .workstation import maintenance

    for name, run in (("index", bootstrap), ("publish", publish), ("maintenance", maintenance)):
        started = time.time()
        try:
            run(store())
        except Exception as exc:  # a warm-up failure must not take the server down
            print(f"warm-up {name} failed after {time.time() - started:.1f}s: "
                  f"{type(exc).__name__}: {exc}", flush=True)
            continue
        print(f"warm-up {name} finished in {time.time() - started:.1f}s", flush=True)
        if stop.is_set():
            return

    if collect:
        from .daemon import Daemon
        Daemon(store().cfg).run(stop_event=stop)


def serve(host: str = "127.0.0.1", port: int = 8788, collect: bool = False) -> None:
    import threading

    import uvicorn

    stop = threading.Event()
    # Warm-up runs behind the bind, so the surfaces answer immediately. What it
    # produces is the workstation's own health and assessments; until it lands,
    # /api/workstation/v1/health reports `not_running`, which is the truthful
    # reading of a worker that has not run yet rather than a defect.
    worker = threading.Thread(target=_warm_up, args=(stop, collect), daemon=True)
    worker.start()
    try:
        uvicorn.run(app, host=host, port=port, log_level="warning")
    finally:
        stop.set()
        worker.join(timeout=2)


from .intel_api import router as intelligence_router
app.include_router(intelligence_router(store))
from .workstation_api import router as workstation_router
app.include_router(workstation_router(store))
app.mount('/workstation', StaticFiles(directory=CONSOLE.parent / 'workstation', html=True), name='workstation')
app.mount('/intelligence', StaticFiles(directory=CONSOLE.parent / 'intelligence', html=True), name='intelligence')
# The command environment (docs/PLAN-UNIFICATION.md Stage B). It is additive:
# the four existing surfaces are untouched, so nothing regresses while it is
# built. `/shared` publishes the token layer both applications read; `/static`
# publishes the Natural Earth geometry the globe already depends on, rather
# than duplicating 133 KB of coastline into a second directory.
app.mount('/command', StaticFiles(directory=CONSOLE.parent / 'command', html=True), name='command')
app.mount('/shared', StaticFiles(directory=CONSOLE.parent / 'shared'), name='shared')
app.mount('/static', StaticFiles(directory=CONSOLE.parent / 'static'), name='static')
