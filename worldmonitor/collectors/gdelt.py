"""GDELT 2.0 event export.

The DOC query API rate-limits shared IPs hard (HTTP 429), so this reads the
static 15-minute CSV exports instead. Those are plain files on a CDN and also
give us a resumable backfill path: every past slice has a stable URL.
"""

from __future__ import annotations

import csv
import io
import math
import time
import zipfile
from datetime import datetime, timedelta, timezone

import httpx

from ..model import Event, stable_uid
from .base import Batch, clamp, http_get, register

LASTUPDATE_URL = "http://data.gdeltproject.org/gdeltv2/lastupdate.txt"
SLICE_URL = "http://data.gdeltproject.org/gdeltv2/{stamp}.export.CSV.zip"

# Column offsets in the 61-field v2 export record (verified against a live slice).
C_GLOBALEVENTID = 0
C_ACTOR1NAME = 6
C_ACTOR2NAME = 16
C_EVENTROOTCODE = 28
C_QUADCLASS = 29
C_GOLDSTEIN = 30
C_NUMMENTIONS = 31
C_NUMSOURCES = 32
C_AVGTONE = 34
C_GEO_COUNTRY = 53
C_GEO_FULLNAME = 52
C_GEO_LAT = 56
C_GEO_LON = 57
C_DATEADDED = 59
C_SOURCEURL = 60

# CAMEO root code -> our category vocabulary.
_ROOT_CATEGORY = {
    "14": "protest",
    "13": "conflict",
    "15": "conflict",
    "16": "conflict",
    "17": "conflict",
    "18": "conflict",
    "19": "conflict",
    "20": "conflict",
    "06": "cooperation",
    "07": "cooperation",
    "08": "cooperation",
}

# Diplomacy/cooperation chatter is high-volume and low-signal; require corroboration.
MIN_MENTIONS_SOFT = 5


def _f(value: str) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _severity(goldstein: float | None, tone: float | None, mentions: float | None,
              quadclass: str) -> float:
    # Goldstein runs +10 (most cooperative) to -10 (most conflictual).
    g = 0.0 if goldstein is None else goldstein
    base = (10.0 - g) / 20.0
    t = 0.0 if tone is None else tone
    tone_term = clamp((-t) / 15.0)          # negative coverage tone -> higher
    m = 1.0 if not mentions else mentions
    reach = clamp(math.log10(m + 1.0) / 2.0)  # ~100 mentions saturates
    sev = 0.55 * base + 0.25 * tone_term + 0.20 * reach
    if quadclass == "4":                    # material conflict
        sev += 0.10
    return clamp(sev)


def _parse_slice(blob: bytes, stamp: str) -> list[Event]:
    events: list[Event] = []
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        member = z.namelist()[0]
        text = z.read(member).decode("utf-8", "replace")
    for row in csv.reader(io.StringIO(text), delimiter="\t"):
        if len(row) < 61:
            continue
        root = row[C_EVENTROOTCODE].zfill(2)
        category = _ROOT_CATEGORY.get(root, "diplomacy")
        mentions = _f(row[C_NUMMENTIONS]) or 0.0
        if category in ("diplomacy", "cooperation") and mentions < MIN_MENTIONS_SOFT:
            continue
        lat, lon = _f(row[C_GEO_LAT]), _f(row[C_GEO_LON])
        goldstein, tone = _f(row[C_GOLDSTEIN]), _f(row[C_AVGTONE])
        a1 = row[C_ACTOR1NAME].strip() or "UNKNOWN"
        a2 = row[C_ACTOR2NAME].strip()
        place = row[C_GEO_FULLNAME].strip() or "unlocated"
        title = f"{a1} -> {a2 or 'n/a'} [CAMEO {row[26] or root}] @ {place}"
        ts = _slice_ts(row[C_DATEADDED]) or _slice_ts(stamp) or time.time()
        events.append(
            Event(
                uid=stable_uid("gdelt", row[C_GLOBALEVENTID]),
                ts=ts,
                source="gdelt",
                category=category,
                title=title,
                severity=_severity(goldstein, tone, mentions, row[C_QUADCLASS]),
                lat=lat,
                lon=lon,
                country=row[C_GEO_COUNTRY].strip() or None,
                url=row[C_SOURCEURL].strip() or None,
                raw={
                    "root": root,
                    "quad": row[C_QUADCLASS],
                    "goldstein": goldstein,
                    "tone": tone,
                    "mentions": mentions,
                    "sources": _f(row[C_NUMSOURCES]),
                    "actor1": a1,
                    "actor2": a2,
                    "actor1_code": row[5].strip() or None,
                    "actor2_code": row[15].strip() or None,
                },
            )
        )
    return events


def _slice_ts(stamp: str) -> float | None:
    try:
        dt = datetime.strptime(stamp.strip(), "%Y%m%d%H%M%S")
    except (ValueError, AttributeError):
        return None
    return dt.replace(tzinfo=timezone.utc).timestamp()


def latest_slice_url() -> tuple[str, str]:
    """(url, stamp) of the most recent published export slice."""
    text = http_get(LASTUPDATE_URL).text
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[-1].endswith("export.CSV.zip"):
            url = parts[-1]
            stamp = url.rsplit("/", 1)[-1].split(".")[0]
            return url, stamp
    raise RuntimeError("no export slice in lastupdate.txt")


def fetch_slice(stamp: str) -> list[Event]:
    """Fetch one 15-minute slice by its YYYYMMDDHHMMSS stamp."""
    blob = http_get(SLICE_URL.format(stamp=stamp)).content
    return _parse_slice(blob, stamp)


def slice_stamps(hours: int, end: datetime | None = None) -> list[str]:
    """Stamps for every 15-minute slice in the trailing `hours` window."""
    end = end or datetime.now(timezone.utc)
    # Slices land on :00 :15 :30 :45; round down and skip the in-flight one.
    end = end.replace(minute=(end.minute // 15) * 15, second=0, microsecond=0)
    end -= timedelta(minutes=15)
    return [
        (end - timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S")
        for i in range(int(hours * 4))
    ]


def _earlier_stamps(stamp: str, count: int) -> list[str]:
    """The `count` 15-minute stamps immediately before `stamp`, newest first."""
    try:
        dt = datetime.strptime(stamp.strip(), "%Y%m%d%H%M%S")
    except (ValueError, AttributeError):
        return []
    return [(dt - timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S")
            for i in range(1, count + 1)]


@register("gdelt")
def collect() -> Batch:
    """Fetch whatever export `lastupdate.txt` is currently pointing at.

    Only the newest slice is exposed, so a run that lands late skips one
    entirely — the poller genuinely misses slices, and hours holding 4, 3 and 1
    have all been observed. Naming the slice here lets the store record which
    ones were actually collected, so a later backfill refills the gaps instead
    of re-downloading everything the poller already has.

    `lastupdate.txt` names a slice a couple of minutes before the CDN actually
    serves the zip, so the announced URL can still 404 when we ask for it. That
    is a publishing race, not a missing slice: the same URL succeeds minutes
    later. Since it is the *only* thing the file announces, treating the 404 as
    a failed run threw away the whole cycle. Past slices have stable URLs, so
    fall back to the newest one actually published and carry a warning. The
    announced stamp is deliberately left unrecorded, so backfill still fills it.
    """
    url, stamp = latest_slice_url()
    warnings: tuple[str, ...] = ()
    try:
        blob = http_get(url).content
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 404:
            raise
        for older in _earlier_stamps(stamp, 4):
            try:
                blob = http_get(SLICE_URL.format(stamp=older)).content
            except httpx.HTTPStatusError as fallback_exc:
                if fallback_exc.response.status_code != 404:
                    raise
                continue
            warnings = (f"announced slice {stamp} is not published yet;"
                        f" collected {older} instead",)
            stamp = older
            break
        else:
            raise

    return Batch(_parse_slice(blob, stamp),
                 slices=((f"gdelt:{stamp}", _slice_ts(stamp)),),
                 warnings=warnings)
