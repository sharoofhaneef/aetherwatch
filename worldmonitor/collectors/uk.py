"""Key-free UK context. Parsers reject changed schemas instead of inventing data."""
from __future__ import annotations

import csv
import io
import math
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .base import Batch, http_get, register
from ..model import Event, Observation, Series, stable_uid
from ..source_registry import FUEL_URL, FLOOD_URL, ONS_URL


def timestamp(value):
    parsed=datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def number(value):
    result = float(str(value).replace(',', '').strip())
    if not math.isfinite(result) or result < 0:
        raise ValueError('Invalid official observation value')
    return result


def parse_ons(data):
    if not isinstance(data, dict) or not isinstance(data.get('months'), list):
        raise ValueError('ONS response has no monthly observations')
    description = data.get('description', {})
    if description.get('cdid', '').upper() != 'D7BT':
        raise ValueError('Unexpected ONS series identity; expected D7BT')
    title = description.get('title', '').lower()
    if '2015' not in title or '100' not in title:
        raise ValueError('ONS index base changed; unit mapping must be reviewed')
    observations=[]
    for row in data['months']:
        if row.get('value') in ('', None):
            continue
        date = datetime.strptime(row['date'], '%Y %b').replace(tzinfo=timezone.utc).timestamp()
        observations.append(Observation('uk.cpi.all_items', date, number(row['value'])))
    if not observations:
        raise ValueError('ONS returned no usable monthly values')
    return Batch([], observations=tuple(observations), series=(Series('uk.cpi.all_items','uk_ons','financial','index_2015_100','UK CPI all items (2015=100)'),))


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
    def handle_starttag(self, tag, attrs):
        if tag=='a':
            href=dict(attrs).get('href','')
            if urlsplit(href).path.lower().endswith('.csv'):
                self.links.append(href)


def parse_fuel(text):
    rows=list(csv.reader(io.StringIO(text.lstrip('\ufeff'))))
    header_index=None
    for i,row in enumerate(rows[:30]):
        joined=' '.join(row).lower()
        if ('ulsp' in joined or 'petrol' in joined) and ('ulsd' in joined or 'diesel' in joined):
            header_index=i
            break
    if header_index is None:
        raise ValueError('Fuel CSV header not recognized')
    header=[v.lower().strip() for v in rows[header_index]]
    petrol=next(i for i,v in enumerate(header) if 'ulsp' in v or 'petrol' in v)
    diesel=next(i for i,v in enumerate(header) if 'ulsd' in v or 'diesel' in v)
    # Official release describes these columns in pence/litre. Reject plausible
    # currency-unit changes (e.g. pounds/litre) rather than silently relabel them.
    observations=[]
    for row in rows[header_index+1:]:
        if len(row)<=max(petrol,diesel):
            continue
        date=None
        for fmt in ('%d/%m/%Y','%Y-%m-%d','%d/%m/%y','%d %B %Y'):
            try:
                date=datetime.strptime(row[0].strip(),fmt).replace(tzinfo=timezone.utc).timestamp()
                break
            except ValueError:
                pass
        if date is None:
            continue
        for sid,index in (('uk.fuel.petrol',petrol),('uk.fuel.diesel',diesel)):
            value=number(row[index])
            if not 10<=value<=1000:
                raise ValueError('Fuel price outside supported pence/litre range; review units')
            observations.append(Observation(sid,date,value))
    if not observations:
        raise ValueError('Fuel CSV contained no dated prices')
    return Batch([],observations=tuple(observations),series=(
        Series('uk.fuel.petrol','uk_fuel','financial','pence_per_litre','UK average petrol'),
        Series('uk.fuel.diesel','uk_fuel','financial','pence_per_litre','UK average diesel')))


def parse_floods(data):
    if not isinstance(data,dict) or not isinstance(data.get('items'),list):
        raise ValueError('EA response has no alert list; not a confirmed empty collection')
    events=[]
    for row in data['items']:
        level=int(row['severityLevel'])
        if level not in (1,2,3,4):
            raise ValueError('Unknown EA severity level')
        area=row.get('floodArea',{})
        aid=row.get('floodAreaID') or area.get('@id') or row.get('@id')
        date=row.get('timeMessageChanged') or row.get('timeSeverityChanged') or row.get('timeRaised')
        if not aid or not date:
            raise ValueError('Flood alert missing identity or timestamp')
        title=f"{row.get('severity','Flood notice')}: {row.get('description') or area.get('label') or aid}"
        events.append(Event(stable_uid('uk_flood',aid),timestamp(date),'uk_flood','flood',title,
                            {1:1.0,2:.7,3:.35,4:0}[level],region='EUROPE',country='GB',
                            url=row.get('@id') or f'{FLOOD_URL}/id/floods',
                            raw={'severityLevel':level,'county':area.get('county','England'),
                                 'area_id':aid,'status':'withdrawn' if level==4 else 'active'}))
    return Batch(events)


@register('uk_ons')
def collect_ons():
    return parse_ons(http_get(ONS_URL+'/data',as_json=True))


@register('uk_fuel')
def collect_fuel():
    parser=Links()
    parser.feed(http_get(FUEL_URL).text)
    candidates=[]
    for link in parser.links:
        url=urljoin(FUEL_URL,link)
        if urlsplit(url).hostname=='assets.publishing.service.gov.uk':
            candidates.append(url)
    if not candidates:
        raise ValueError('Official fuel release has no CSV attachment')
    # Choose by parsed coverage, not by a filename that changes every release.
    batches=[parse_fuel(http_get(url).text) for url in dict.fromkeys(candidates)]
    return max(batches,key=lambda batch:max(o.ts for o in batch.observations))


@register('uk_flood')
def collect_flood():
    # The EA real-time API is Beta and slow in a specific, measured way. Over
    # ~25 timed calls for the same 20 KB response: most return in 1-6s, but the
    # service drops into windows where every call takes 50-60s, and at ~60s the
    # server hangs up mid-response (RemoteProtocolError) rather than answering.
    #
    # So the old single 20s attempt lost the run for the whole of every slow
    # window. Retrying against a short timeout does not rescue it either — that
    # measured 2/8 during one such window, because nothing lands between 6s and
    # 50s; the service is simply in slow mode. The fix is to ride the slow mode
    # out. 70s clears the observed 60s ceiling and costs nothing in the common
    # case, since a fast reply still returns in about two seconds. One retry
    # covers the hang-up, which a fresh connection usually survives.
    return parse_floods(http_get(FLOOD_URL+'/id/floods',as_json=True,
                                 timeout=70,retries=1))
