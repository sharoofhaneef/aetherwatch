"""Official-source candidates. Directory inclusion never activates collection."""
from __future__ import annotations
from datetime import datetime, timezone
import calendar
import hashlib
import json
import time
from urllib.parse import urlsplit
import feedparser

from .source_registry import coverage
from .model import Event

# Access and licence details are intentionally unverified where not established
# by an existing connector. These entries cannot claim validated active coverage.
CANDIDATES = (
 ('parliament','UK Parliament','politics','GB','https://www.parliament.uk/site-information/rss-feeds/','rss'),
 ('un_peace','UN Peacekeeping','conflict','Global','https://peacekeeping.un.org/en','directory'),
 ('ecb','European Central Bank','economy','EU','https://www.ecb.europa.eu/home/html/rss.en.html','rss'),
 ('world_bank','World Bank','economy','Global','https://datahelpdesk.worldbank.org/knowledgebase/topics/125589-developer-information','directory'),
 ('eia','US Energy Information Administration','energy','US / Global','https://www.eia.gov/opendata/','directory'),
 ('who','World Health Organization','health','Global','https://www.who.int/emergencies/disease-outbreak-news','directory'),
 ('reliefweb','OCHA ReliefWeb','humanitarian','Global','https://apidoc.reliefweb.int/','directory'),
 ('cisa_kev','CISA','cyber','US / Global','https://www.cisa.gov/known-exploited-vulnerabilities-catalog','kev'),
)


def directory(store,at=None):
    existing=[]
    for spec in coverage(store,at):
        # A past successful collection alone is not a full connector validation.
        existing.append(dict(spec,jurisdiction=spec['geography'],language='source-dependent',authority=spec['name'],ownership=spec['name'],
            access_requirements=spec['credentials'],revision_behavior='Append changed evidence at retrieval time',
            lifecycle='degraded' if spec['status'] in {'error','stale','partial'} else 'candidate',
            validation='Existing collection history; full timestamp/evidence/update validation not certified'))
    for key,name,category,jurisdiction,url,parser in CANDIDATES:
        existing.append(dict(id=key,name=name,category=category,jurisdiction=jurisdiction,geography=jurisdiction,
            language='English entry point; source-dependent',subject=category,authority=name,ownership=name,url=url,
            access_requirements='Review source terms and registration before enabling',licence='Not verified; metadata/reference retention only',
            cadence_s=86400,revision_behavior='Retain versions; update behavior requires live validation',lifecycle='candidate',status='not_validated',
            enabled=False,archive_excerpt=False,parser=parser,validation='No live collection test performed'))
    return existing


def parse_registered(payload: bytes, source: str, retrieved=None):
    """Bounded offline parsing for connector validation; never fetches a URL.

    Source timestamps are mandatory; retrieval time is never substituted for a
    missing publication date. A parser fixture does not activate the connector.
    """
    if len(payload)>5*1024*1024: raise ValueError('Document exceeds 5 MB limit')
    definition=next((s for s in CANDIDATES if s[0]==source),None)
    if not definition: raise ValueError('Source is not registered')
    key,name,category,jurisdiction,url,parser=definition
    retrieved=time.time() if retrieved is None else retrieved
    entries=[]
    if parser=='kev':
        data=json.loads(payload)
        for item in data.get('vulnerabilities',[])[:1000]:
            ts=datetime.fromisoformat(item['dateAdded']).replace(tzinfo=timezone.utc).timestamp()
            entries.append((item['cveID'],item['cveID']+': '+item['vulnerabilityName'],ts,url,{'vendor':item.get('vendorProject'),'due_date':item.get('dueDate'),'attribution':name}))
    elif parser=='rss':
        feed=feedparser.parse(payload)
        if feed.bozo: raise ValueError('Malformed feed')
        for item in feed.entries[:1000]:
            date=item.get('published_parsed') or item.get('updated_parsed')
            link=item.get('link','')
            if not date or not item.get('title') or urlsplit(link).scheme not in {'https','http'}: continue
            entries.append((item.get('id') or link,item.title,calendar.timegm(date),link,{'attribution':name}))
    else: raise ValueError('This directory entry has no validated machine-readable connector')
    result=[]
    for identifier,title,ts,link,metadata in entries:
        if ts>retrieved+300: raise ValueError('Source date is later than retrieval time')
        result.append(Event(uid=hashlib.sha256((source+':'+identifier).encode()).hexdigest(),ts=ts,source=source,category=category,title=title,severity=0,
            region='GLOBAL',country=None,url=link,raw=dict(metadata,feed=name,analysis_scope='headline',retrieved=retrieved)))
    if not result: raise ValueError('No records with usable timestamps and evidence references')
    return result
