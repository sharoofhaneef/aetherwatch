"""Thumbnail cache for the briefing.

The dashboard is a single file opened from file:// with no network, so a photo
has to arrive as a data: URI baked into the page. It does NOT go into
snapshot.json: that document is the sentinel contract, and padding it with a
few hundred KB of base64 to decorate a UI would corrupt what it is for. The
snapshot carries the image URL and a cache key; render.py resolves keys to
data: URIs at bake time.

Images are re-encoded rather than passed through. Outlet thumbnails range from
6 KB (BBC, Guardian — already thumbnails) to 408 KB (Sky, full 1920x1080), and
inlining the latter would quadruple the page.
"""

from __future__ import annotations

import base64
import hashlib
import io
import time
from pathlib import Path

import httpx

from .config import CONFIG, Config

# Baked into a page that must stay a few hundred KB, and displayed in a strip
# roughly 200 px wide. Anything larger is spent bandwidth.
THUMB_BOX = (360, 240)
JPEG_QUALITY = 72

# Refuse anything that is not plausibly a news thumbnail before decoding it.
MAX_DOWNLOAD_BYTES = 4 * 1024 * 1024
_ALLOWED_SCHEMES = ("https", "http")


def key_for(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def media_dir(cfg: Config = CONFIG) -> Path:
    d = cfg.data_dir / "media"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cache_path(key: str, cfg: Config = CONFIG) -> Path:
    return media_dir(cfg) / f"{key}.jpg"


def fetch(url: str, cfg: Config = CONFIG) -> str | None:
    """Download, downscale and cache one thumbnail. Returns its key, or None.

    Every failure mode is a None: a missing photo must never be able to take
    down a poll cycle, and a feed is an untrusted source of URLs.
    """
    if not url or not url.split(":", 1)[0].lower() in _ALLOWED_SCHEMES:
        return None
    key = key_for(url)
    path = cache_path(key, cfg)
    if path.exists():
        return key
    try:
        # follow_redirects is not httpx's default and is not optional here:
        # wire thumbnails are routinely served behind a CDN redirect, and
        # without it every one of those becomes a silent None.
        with httpx.stream("GET", url, timeout=cfg.http_timeout_s,
                          follow_redirects=True,
                          headers={"User-Agent": cfg.user_agent}) as r:
            if r.status_code != 200:
                return None
            if not (r.headers.get("content-type") or "").startswith("image/"):
                return None
            buf = io.BytesIO()
            for chunk in r.iter_bytes(64 * 1024):
                buf.write(chunk)
                if buf.tell() > MAX_DOWNLOAD_BYTES:
                    return None
        from PIL import Image
        img = Image.open(io.BytesIO(buf.getvalue()))
        img = img.convert("RGB")
        img.thumbnail(THUMB_BOX)
        img.save(path, "JPEG", quality=JPEG_QUALITY, optimize=True)
        return key
    except Exception:
        return None


def harvest(store, cfg: Config = CONFIG, limit: int = 8,
            hours: float = 6.0, log=lambda _m: None) -> int:
    """Cache thumbnails for recent wire items that do not have one yet.

    Bounded per sweep: the poller runs every 60s and a news photo is not worth
    a stall. Whatever is missed is picked up next cycle.
    """
    fetched = 0
    for e in store.wire_events(time.time() - hours * 3600, limit=200):
        if fetched >= limit:
            break
        url = e.get("image")
        if not url or cache_path(key_for(url), cfg).exists():
            continue
        if fetch(url, cfg):
            fetched += 1
    if fetched:
        log(f"media: cached {fetched} thumbnails")
    return fetched


def data_uris(keys, cfg: Config = CONFIG) -> dict[str, str]:
    """Resolve cache keys to inline data: URIs, for bake time only."""
    out = {}
    for key in dict.fromkeys(k for k in keys if k):
        path = cache_path(key, cfg)
        if not path.exists():
            continue
        blob = base64.b64encode(path.read_bytes()).decode("ascii")
        out[key] = f"data:image/jpeg;base64,{blob}"
    return out


def prune(cfg: Config = CONFIG, keep_days: float = 3.0) -> int:
    """Drop cached thumbnails older than the briefing would ever show."""
    cutoff = time.time() - keep_days * 86400
    removed = 0
    for path in media_dir(cfg).glob("*.jpg"):
        if path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            removed += 1
    return removed
