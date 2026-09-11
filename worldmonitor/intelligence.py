"""Evidence-backed stories, conservative impact rules and persistent watches.

No language model or remote service is used. Inference is always separate from
the observations that triggered it. Reads never update the knowledge history.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import uuid
from collections import defaultdict
from urllib.parse import urlsplit

from .model import Event
from .source_registry import archive_allowed, coverage, FUEL_URL, ONS_URL

VERSION = 1
EXCLUDED = {'gdelt', 'markets', 'polymarket', 'iss'}
STOP = set('the a an in on at to for of and with from as by is are has have after over amid says said new'.split())
RULES = {
 'fuel_transport': {
  'label': 'Fuel and transport costs',
  'mechanism': 'Disrupted oil supply or fuel transport can increase wholesale costs. UK pump prices also depend on exchange rates, taxes and retailer pricing.',
  'consequence': 'UK drivers and transport-dependent businesses could face higher costs if disruption persists and reaches retail prices.',
  'watch': 'Compare subsequent DESNZ petrol and diesel releases; look for evidence that supply or routes have recovered.',
  'series': ['uk.fuel.petrol', 'uk.fuel.diesel'],
 },
 'food_goods': {
  'label': 'Food, goods and deliveries',
  'mechanism': 'Disrupted shipping, ports or food production can delay goods and raise supplier costs. UK exposure depends on the goods and routes involved.',
  'consequence': 'Some UK deliveries or product prices could be affected. A UK shortage or price increase has not been established by these reports.',
  'watch': 'Look for UK supplier or port confirmation, restored routes and subsequent consumer-price releases; national inflation alone cannot attribute the cause.',
  'series': ['uk.cpi.all_items'],
 },
 'hazard_services': {
  'label': 'Travel and essential services',
  'mechanism': 'Flooding and other physical hazards can interrupt roads, utilities and access to services within the affected area.',
  'consequence': 'People in the named area may need to check local travel and service notices. An alert alone does not establish an outage or road closure.',
  'watch': 'Follow the issuing agency for changes, withdrawal or escalation; confirm disruption with the relevant transport or service operator.',
  'series': [],
 },
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()[:24]


def tokens(title):
    return set(re.findall(r'[a-z0-9]+', title.lower())) - STOP


def _rows(c, sql, args=()):
    cur = c.execute(sql, args)
    keys = [d[0] for d in cur.description]
    return [dict(zip(keys, row)) for row in cur.fetchall()]


def ingest(c, events, ingested):
    """Called within the Store write transaction; conservative grouping only."""
    for event in events:
        if event.source in EXCLUDED or event.category in ('market', 'orbital'):
            continue
        meta = {key: event.raw[key] for key in ('severityLevel', 'county', 'area_id', 'status', 'outlet_country', 'outlet_kind') if key in event.raw}
        fingerprint = digest(sorted(tokens(event.title)))
        eid = digest([event.uid, event.title, event.ts, event.category, meta, event.url])
        latest = c.execute('SELECT id,metadata FROM intel_evidence WHERE uid=? ORDER BY ingested DESC,rowid DESC LIMIT 1', (event.uid,)).fetchone()
        if latest and (latest[0] == eid or json.loads(latest[1]).get('_content_hash')==eid):
            continue
        meta['_content_hash']=eid
        # A source can revert to an earlier wording: retain that later arrival too.
        if c.execute('SELECT 1 FROM intel_evidence WHERE id=?', (eid,)).fetchone():
            eid = uuid.uuid4().hex
        story = None
        if latest:
            membership = c.execute('SELECT story_id FROM intel_membership WHERE evidence_id=? AND until IS NULL', (latest[0],)).fetchone()
            story = membership[0] if membership else None
        if story is None:
            candidates = _rows(c, '''SELECT DISTINCT m.story_id, COALESCE(NULLIF(e.title,''),t.title,v.title,'') AS title,
                e.country,e.ts FROM intel_evidence e JOIN intel_membership m ON m.evidence_id=e.id
                LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
                LEFT JOIN events v ON v.uid=e.uid WHERE m.until IS NULL AND e.category=? AND e.region=?
                AND e.ts BETWEEN ? AND ? ORDER BY e.ts DESC LIMIT 100''',
                (event.category, event.region, event.ts - 2 * 86400, event.ts + 2 * 86400))
            scores = {}
            words = tokens(event.title)
            for candidate in candidates:
                if event.country != candidate['country']:
                    continue
                other = tokens(candidate['title'])
                score = len(words & other) / max(1, len(words | other))
                if len(words & other) >= 4 and score >= .8:
                    scores[candidate['story_id']] = max(score, scores.get(candidate['story_id'], 0))
            ranked = sorted(scores.items(), key=lambda pair: -pair[1])
            if ranked and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= .1):
                story = ranked[0][0]
        if story is None:
            story = uuid.uuid4().hex
            c.execute('INSERT INTO intel_stories VALUES(?,?,?,?,?,?)',
                      (story, ingested, event.category, event.region, event.country,
                       event.title if archive_allowed(event.source) else 'Tracked news event'))
        publisher = event.raw.get('feed') or urlsplit(event.url or '').hostname or event.source
        c.execute('INSERT INTO intel_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (eid, event.uid, ingested, event.ts, event.source, event.category,
                   event.region, event.country, event.title if archive_allowed(event.source) else '',
                   event.url, publisher, fingerprint, json.dumps(meta)))
        c.execute('INSERT INTO intel_membership VALUES(?,?,?,NULL)', (eid, story, ingested))
        if not archive_allowed(event.source):
            # Same retention horizon as the original corpus. Never update the
            # events row: doing so would rewrite existing snapshot replay inputs.
            c.execute('INSERT INTO intel_retained_text VALUES(?,?)',(eid,event.title))


def bootstrap(store, limit=5000):
    """Bounded, resumable indexing of retained news/hazards, never fake old arrival."""
    with store._conn() as c:
        records = _rows(c, '''SELECT e.* FROM events e WHERE e.source NOT IN ('gdelt','markets','polymarket','iss')
          AND e.category NOT IN ('market','orbital') AND NOT EXISTS
          (SELECT 1 FROM intel_evidence i WHERE i.uid=e.uid) ORDER BY e.ts DESC LIMIT ?''', (limit,))
        now = time.time()
        for record in reversed(records):
            fields = {key: record[key] for key in Event.__dataclass_fields__}
            fields['raw'] = json.loads(fields['raw'])
            ingest(c, [Event(**fields)], now)
        c.execute("INSERT OR REPLACE INTO intel_state VALUES('last_indexed',?)", (str(now),))
    return len(records)


def evidence(store, story_id, at=None):
    cutoff = time.time() if at is None else at
    with store._conn() as c:
        result = _rows(c, '''SELECT e.*, CASE WHEN e.title!='' THEN e.title
            WHEN v.ingested<=? THEN COALESCE(t.title,v.title) ELSE '' END AS available_title,
            v.uid IS NOT NULL AS original_in_store
            FROM intel_evidence e JOIN intel_membership m ON m.evidence_id=e.id
            LEFT JOIN events v ON v.uid=e.uid
            LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
            WHERE m.story_id=? AND e.ingested<=? AND m.since<=?
            AND (m.until IS NULL OR m.until>?) ORDER BY e.ingested,e.rowid''',
            (cutoff, story_id, cutoff, cutoff, cutoff))
    for row in result:
        title=row.pop('available_title')
        if not archive_allowed(row['source']) and digest(sorted(tokens(title)))!=row['fingerprint']:
            title=''
        row['title'] = title or 'Original headline unavailable; source reference retained'
        row['metadata'] = json.loads(row['metadata'])
        row['metadata'].pop('_content_hash',None)
        row['excerpt_archived'] = archive_allowed(row['source'])
        row['location_precision'] = 'named flood area' if row['source'] == 'uk_flood' else 'country or broad region'
    return result


def _latest(records):
    latest = {}
    for row in records:
        latest[row['uid']] = row
    return list(latest.values())


def stories(store, at=None, limit=100, offset=0):
    cutoff = time.time() if at is None else at
    with store._conn() as c:
        groups = _rows(c, '''SELECT s.id,MAX(e.ingested) AS updated FROM intel_stories s
            JOIN intel_membership m ON m.story_id=s.id JOIN intel_evidence e ON e.id=m.evidence_id
            WHERE s.created<=? AND e.ingested<=? AND m.since<=? AND (m.until IS NULL OR m.until>?)
            GROUP BY s.id ORDER BY MAX(e.ts) DESC,updated DESC,s.id LIMIT ? OFFSET ?''', (cutoff, cutoff, cutoff, cutoff, limit, offset))
    result = []
    for group in groups:
        rows = evidence(store, group['id'], cutoff)
        current = _latest(rows)
        lead = current[-1]
        result.append(dict(id=group['id'], title=lead['title'], updated=group['updated'],
                           category=lead['category'], region=lead['region'], country=lead['country'],
                           reports=len(current), developments=len(rows),
                           distinct_wordings=len({r['fingerprint'] for r in current}),
                           publishers=len({r['publisher'] for r in current}),
                           certainty='agency_report' if all(archive_allowed(r['source']) for r in current) else 'reported',
                           caveat='Publisher and wording counts do not establish independent confirmation.'))
    return result


def indicators(store, at=None):
    cutoff = time.time() if at is None else at
    result = []
    for sid, label, unit, source, url in (
        ('uk.fuel.petrol', 'UK average petrol', 'pence/litre', 'uk_fuel', FUEL_URL),
        ('uk.fuel.diesel', 'UK average diesel', 'pence/litre', 'uk_fuel', FUEL_URL),
        ('uk.cpi.all_items', 'UK consumer price index', 'index (2015=100)', 'uk_ons', ONS_URL)):
        values = store.series_values(sid, until_ts=cutoff, known_at=cutoff)
        item = dict(series_id=sid, label=label, unit=unit, source=source, url=url,
                    status='insufficient_history', value=None, change=None)
        if values:
            item.update(status='observed', ts=values[-1][0], value=values[-1][1],
                        change=round(values[-1][1] - values[-2][1], 3) if len(values)>1 else None)
        result.append(item)
    return result


def assess(store, story_id, location='GB', at=None):
    rows = _latest(evidence(store, story_id, at))
    if not rows or location != 'GB':
        return []
    text = ' '.join(r['title'] for r in rows).lower()
    # Do not turn a hypothetical, negated, or explicitly denied headline into a trigger.
    tentative = bool(re.search(r'\b(no|not|denies|denied|could|may|might|if|risk of|fear of|fears of)\b', text))
    disrupted = bool(re.search(r'\b(disrupt\w*|block\w*|clos\w*|attack\w*|halt\w*|shortage\w*|damage\w*|delay\w*|drought|flood\w*)\b', text))
    rules = []
    if not tentative and disrupted:
        if re.search(r'\b(oil|fuel|refinery|tanker|petrol|diesel)\b', text):
            rules.append('fuel_transport')
        if re.search(r'\b(shipping|port|ports|canal|suez|grain|wheat|harvest|food|cargo)\b', text):
            rules.append('food_goods')
    local_hazards = [r for r in rows if r['source']=='uk_flood' or
                     (r['country'] in ('GB','GBR','UK') and r['category'] in ('flood','storm','hazard','wildfire'))]
    if local_hazards:
        rules.append('hazard_services')
    result = []
    for key in rules:
        rule = RULES[key]
        support = local_hazards if key=='hazard_services' else rows
        removed = key=='hazard_services' and all(r['metadata'].get('severityLevel')==4 for r in support)
        absent=False
        if key=='hazard_services':
            for record in support:
                seen=store.query('SELECT present FROM intel_presence WHERE source=? AND uid=? AND checked<=? ORDER BY checked DESC LIMIT 1',
                                 (record['source'],record['uid'],time.time() if at is None else at))
                absent=absent or bool(seen and not seen[0][0])
        item = dict(story_id=story_id, location=location, rule=key, version=VERSION,
                    label=rule['label'], status='not_in_latest_feed' if absent else 'withdrawn' if removed else 'possible_impact',
                    observed='Agency hazard notice updated.' if key=='hazard_services' else 'Reports describe a disruption relevant to this pathway.',
                    mechanism=rule['mechanism'], consequence='This notice was absent from the latest successful agency feed. Its current status is unconfirmed; absence does not establish that services are restored.' if absent else 'The agency has withdrawn this warning; this does not itself confirm that all services are restored.' if removed else rule['consequence'],
                    watch=rule['watch'], horizon='Not estimated from available evidence',
                    affected_area=', '.join(sorted({r['metadata'].get('county') or r['country'] or r['region'] for r in support})),
                    evidence_ids=[r['id'] for r in support],
                    indicator_series=rule['series'],
                    uncertainty='Rule-based assessment, not a causal finding or a calibrated forecast. Contradictions require inspecting the individual reports.')
        result.append(item)
    return result


def publish(store):
    """Append only changed assessments, then evaluate all active watches."""
    now = time.time()
    previous=store.query("SELECT value FROM intel_state WHERE key='published_at'")
    since=float(previous[0][0]) if previous else 0
    changed=store.query('''SELECT DISTINCT m.story_id FROM intel_membership m
        JOIN intel_evidence e ON e.id=m.evidence_id WHERE m.until IS NULL
        AND (e.ingested>=? OR m.since>=? OR EXISTS
         (SELECT 1 FROM intel_presence p WHERE p.uid=e.uid AND p.source=e.source AND p.checked>=?))''',(since,since,since))
    for (story_id,) in changed:
        active=assess(store,story_id)
        active_rules={item['rule'] for item in active}
        old=store.query('''SELECT a.document FROM intel_assessments a WHERE a.story_id=? AND a.location='GB'
            AND a.rowid=(SELECT MAX(b.rowid) FROM intel_assessments b
                         WHERE b.story_id=a.story_id AND b.location=a.location AND b.rule=a.rule)''',(story_id,))
        for (document,) in old:
            prior=json.loads(document)
            if prior['rule'] not in active_rules and prior['status']!='not_supported':
                prior.update(status='not_supported',
                    consequence='The latest retained evidence no longer supports this pathway. Review corrections, contradictions or unavailable originals.',
                    evidence_ids=[r['id'] for r in _latest(evidence(store,story_id))])
                active.append(prior)
        for item in active:
            fingerprint = digest(item)
            with store._conn() as c:
                c.execute('BEGIN IMMEDIATE')
                previous = c.execute('SELECT fingerprint FROM intel_assessments WHERE story_id=? AND location=? AND rule=? ORDER BY created DESC,rowid DESC LIMIT 1', (story_id,'GB',item['rule'])).fetchone()
                if not previous or previous[0]!=fingerprint:
                    c.execute('INSERT INTO intel_assessments VALUES(?,?,?,?,?,?,?,?)',
                              (uuid.uuid4().hex,story_id,'GB',item['rule'],VERSION,now,fingerprint,json.dumps(item)))
    with store._conn() as c:
        c.execute("INSERT INTO intel_state VALUES('published_at',?) ON CONFLICT(key) DO UPDATE SET value=MAX(CAST(value AS REAL),CAST(excluded.value AS REAL))",(str(now),))
    evaluate_watches(store)


def briefing(store, location='GB', county='', at=None):
    cutoff = time.time() if at is None else at
    health = coverage(store, cutoff)
    items = stories(store, cutoff, limit=100)
    cards = []
    health_by_source = {s['id']:s['status'] for s in health}
    for story in items:
        for impact in assess(store, story['id'], location, cutoff):
            if county and impact['rule']=='hazard_services' and county.casefold() not in impact['affected_area'].casefold():
                continue
            rows = _latest(evidence(store, story['id'], cutoff))
            state = 'current' if all(health_by_source.get(r['source']) in ('fresh','empty') for r in rows) else 'unverified_freshness'
            cards.append(dict(story=story, assessment=impact, freshness=state))
    return dict(api_version=1, generated_at=time.time(), known_at=at, location=location,
                county=county, coverage_note='UK economic context; local flood coverage is England only. A county filter applies only to local hazards.' if location=='GB' else 'Global reporting available; detailed local impact rules are not available for this country.',
                cards=cards, indicators=indicators(store, cutoff) if location=='GB' else [],
                sources=health, stories_considered=len(items), limit=100,
                prediction_status='No calibrated impact forecasts are published.',
                empty_note='No supported impact assessment in the indexed window. This is not an all-clear.')


def edit_membership(store, *, operation, story_id=None, target_id=None, evidence_ids=None, edit_id=None):
    now = time.time()
    with store._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if operation=='undo':
            row = c.execute('SELECT before_json,after_json,undone FROM intel_edits WHERE id=?', (edit_id,)).fetchone()
            if not row or row[2]:
                raise ValueError('Edit does not exist or has already been undone')
            before, after = json.loads(row[0]), json.loads(row[1])
            for eid, sid in after.items():
                actual = c.execute('SELECT story_id FROM intel_membership WHERE evidence_id=? AND until IS NULL', (eid,)).fetchone()
                if not actual or actual[0]!=sid:
                    raise ValueError('A later edit changed this evidence; undo that edit first')
            mapping = before
        else:
            if not c.execute('SELECT 1 FROM intel_stories WHERE id=?',(story_id,)).fetchone():
                raise ValueError('Story not found')
            current = dict(c.execute('SELECT evidence_id,story_id FROM intel_membership WHERE story_id=? AND until IS NULL', (story_id,)))
            if operation=='merge':
                if target_id==story_id or not c.execute('SELECT 1 FROM intel_membership WHERE story_id=? AND until IS NULL',(target_id,)).fetchone():
                    raise ValueError('Choose a different existing target story')
                before=current
            elif operation=='split':
                requested=set(evidence_ids or [])
                if not requested or not requested < set(current):
                    raise ValueError('Select some, but not all, evidence from this story')
                before={eid:current[eid] for eid in requested}
                target_id=uuid.uuid4().hex
                seed=c.execute('SELECT category,region,country,seed_title FROM intel_stories WHERE id=?',(story_id,)).fetchone()
                c.execute('INSERT INTO intel_stories VALUES(?,?,?,?,?,?)',(target_id,now,*seed))
            else:
                raise ValueError('Unknown edit operation')
            if not before:
                raise ValueError('Story has no current evidence')
            mapping={eid:target_id for eid in before}
        for eid,sid in mapping.items():
            c.execute('UPDATE intel_membership SET until=? WHERE evidence_id=? AND until IS NULL',(now,eid))
            c.execute('INSERT INTO intel_membership VALUES(?,?,?,NULL)',(eid,sid,now))
        if operation=='undo':
            c.execute('UPDATE intel_edits SET undone=? WHERE id=?',(now,edit_id))
        else:
            edit_id=uuid.uuid4().hex
            c.execute('INSERT INTO intel_edits VALUES(?,?,?,?,?,NULL)',(edit_id,now,operation,json.dumps(before),json.dumps(mapping)))
    return dict(edit_id=edit_id, story_id=target_id or next(iter(mapping.values())), operation=operation)


def save_watch(store, story_id, location='GB'):
    if not evidence(store, story_id):
        raise ValueError('Story not found')
    with store._conn() as c:
        c.execute('INSERT INTO intel_watches(id,story_id,location,created) VALUES(?,?,?,?) ON CONFLICT(story_id,location) DO UPDATE SET enabled=1', (uuid.uuid4().hex,story_id,location,time.time()))
    evaluate_watches(store)
    return watches(store)


def watches(store):
    with store._conn() as c:
        items=_rows(c,'SELECT * FROM intel_watches ORDER BY created DESC')
        updates=_rows(c,'SELECT * FROM intel_updates ORDER BY id DESC LIMIT 100')
    for update in updates:
        update['document']=json.loads(update['document'])
    return dict(items=items,updates=updates,limit=100)


def evaluate_watches(store):
    health={s['id']:s['status'] for s in coverage(store)}
    current_indicators={i['series_id']:i for i in indicators(store)}
    for watch in watches(store)['items']:
        if not watch['enabled']:
            continue
        rows=_latest(evidence(store,watch['story_id']))
        impacts=assess(store,watch['story_id'],watch['location'])
        dependencies={r['source'] for r in rows}
        measured={sid:current_indicators[sid] for impact in impacts for sid in impact['indicator_series']}
        dependencies.update(item['source'] for item in measured.values())
        state='suspended' if not rows or any(health.get(s) not in ('fresh','empty') for s in dependencies) else 'watching'
        # Identical syndicated wording and repeated polls do not change the digest.
        signal=digest([sorted({(r['fingerprint'],json.dumps(r['metadata'],sort_keys=True)) for r in rows}),
                       [(p['rule'],p['status']) for p in impacts],measured])
        if state==watch['last_state'] and (state=='suspended' or signal==watch['last_fingerprint']):
            continue
        doc=dict(story_id=watch['story_id'], evidence_ids=[r['id'] for r in rows],
                 indicators=measured, conditions=[p['watch'] for p in impacts],
                 message='Evaluation suspended: required evidence is missing, stale or unavailable.' if state=='suspended' else
                         'Watch started; baseline evidence recorded.' if watch['last_fingerprint'] is None else
                         'Evidence, agency status or a linked indicator changed; review the pathway.',
                 outcome='Not causally attributed. Indicator changes are observations, not proof of the proposed consequence.')
        with store._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            actual=c.execute('SELECT last_state,last_fingerprint,enabled FROM intel_watches WHERE id=?',(watch['id'],)).fetchone()
            if not actual or not actual[2] or (actual[0]==state and (state=='suspended' or actual[1]==signal)):
                continue
            c.execute('INSERT INTO intel_updates(watch_id,created,state,document) VALUES(?,?,?,?)',(watch['id'],time.time(),state,json.dumps(doc)))
            c.execute('UPDATE intel_watches SET last_state=?,last_fingerprint=? WHERE id=?',
                      (state,signal if state!='suspended' else watch['last_fingerprint'],watch['id']))
