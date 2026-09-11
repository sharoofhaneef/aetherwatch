"""Source capabilities and collection history, separate from outlet metadata."""
from __future__ import annotations

import time

ONS_URL = 'https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7bt/mm23'
FUEL_URL = 'https://www.gov.uk/government/statistics/weekly-road-fuel-prices'
FLOOD_URL = 'https://environment.data.gov.uk/flood-monitoring'

_SOURCES = {
 'gdelt': ('GDELT', 'Global', 'Media coverage of events', 'https://www.gdeltproject.org/', 'See GDELT source terms', False),
 'rss': ('News outlets', 'Global; uneven English-language coverage', 'Publisher headlines', '', 'Publisher-specific; archive references and fingerprints only', False),
 'usgs': ('USGS', 'Global', 'Earthquakes', 'https://earthquake.usgs.gov/', 'US government public data; attribution retained', True),
 'eonet': ('NASA EONET', 'Global', 'Natural hazards', 'https://eonet.gsfc.nasa.gov/', 'NASA open data; original provider terms apply', False),
 'gdacs': ('GDACS', 'Global', 'Disaster alerts', 'https://www.gdacs.org/', 'See GDACS terms; archive references only', False),
 'swpc': ('NOAA SWPC', 'Global', 'Space weather', 'https://www.swpc.noaa.gov/', 'US government public data; attribution retained', True),
 'markets': ('CoinGecko', 'Selected crypto assets', 'Prices; not household costs', 'https://www.coingecko.com/', 'Provider terms; observations for local research', False),
 'polymarket': ('Polymarket', 'Selected questions', 'Market-implied probabilities; not measured likelihood', 'https://polymarket.com/', 'Provider terms; observations for local research', False),
 'iss': ('Where the ISS at', 'Orbital', 'Display-only telemetry', 'https://wheretheiss.at/', 'Provider terms', False),
 'uk_ons': ('Office for National Statistics', 'UK', 'Monthly consumer price index', ONS_URL, 'Open Government Licence v3.0; source: ONS', True),
 'uk_fuel': ('DESNZ', 'UK national average', 'Weekly petrol and diesel prices', FUEL_URL, 'Open Government Licence v3.0; source: DESNZ', True),
 'uk_flood': ('Environment Agency', 'England', 'Flood alerts and warnings', FLOOD_URL, 'Open Government Licence v3.0; uses Environment Agency flood and river level data from the real-time data API (Beta)', True),
}


def definitions(cfg):
    return [dict(id=key, name=v[0], geography=v[1], subject=v[2], url=v[3],
                 licence=v[4], archive_excerpt=v[5], credentials='none',
                 cadence_s=cfg.collector_intervals_s.get(key, 900),
                 enabled=key in cfg.enabled_collectors)
            for key, v in _SOURCES.items()]


def archive_allowed(source):
    return bool(_SOURCES.get(source, (None,) * 6)[5])


def record_run(store, source, *, ok, fetched, new_rows=0, latest_ts=None, error=None, present_uids=None):
    with store._conn() as c:
        now=time.time()
        c.execute('INSERT INTO collection_runs(source,attempted,ok,fetched,new_rows,latest_ts,error) VALUES(?,?,?,?,?,?,?)',
                  (source, now, int(ok), fetched, new_rows, latest_ts, error))
        if ok and source=='uk_flood' and present_uids is not None:
            present=set(present_uids)
            known={r[0] for r in c.execute('SELECT DISTINCT uid FROM intel_evidence WHERE source=?',(source,))}
            for uid in known | present:
                previous=c.execute('SELECT present FROM intel_presence WHERE source=? AND uid=? ORDER BY checked DESC LIMIT 1',(source,uid)).fetchone()
                value=int(uid in present)
                if previous is None or previous[0]!=value:
                    c.execute('INSERT INTO intel_presence VALUES(?,?,?,?)',(source,uid,now,value))


def coverage(store, at=None):
    now = time.time() if at is None else at
    result = []
    for spec in definitions(store.cfg):
        rows = store.query('SELECT attempted,ok,fetched,new_rows,latest_ts,error FROM collection_runs WHERE source=? AND attempted<=? ORDER BY attempted DESC,id DESC LIMIT 1', (spec['id'], now))
        item = dict(spec, status='never_collected', last_attempt=None, latest_source_time=None)
        if rows:
            attempted, ok, fetched, new_rows, latest_ts, error = rows[0]
            stale = now - attempted > spec['cadence_s'] * 3
            # Release frequency differs from polling cadence for official statistics.
            release_age = {'uk_ons': 65 * 86400, 'uk_fuel': 15 * 86400}.get(spec['id'])
            stale = stale or bool(release_age and latest_ts and now - latest_ts > release_age)
            item.update(status='stale' if stale else 'error' if not ok else 'partial' if error else 'empty' if fetched == 0 else 'fresh',
                        last_attempt=attempted, latest_source_time=latest_ts,
                        fetched=fetched, new_rows=new_rows, error=error)
        if not spec['enabled']:
            item['status'] = 'disabled'
        result.append(item)
    return result
