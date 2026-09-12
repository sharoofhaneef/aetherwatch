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
from collections import Counter, defaultdict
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


def publisher_of(event):
    return event.raw.get('feed') or urlsplit(event.url or '').hostname or event.source


# Grouping thresholds. Two outlets reporting one event share its names, places
# and numbers but rarely its sentence structure, so jaccard penalises them for
# differing headline length: measured across this corpus, genuine cross-outlet
# pairs score .31-.45, far under any jaccard gate strict enough to keep
# unrelated items apart. Containment over the shorter title separates them
# without that penalty.
MIN_SHARED_TOKENS = 4
MIN_CONTAINMENT = .6
# Containment alone lets a very short headline bridge unrelated cases: it is
# divided by the shorter title, so a six-token headline scores .67 against
# anything sharing four words, and one such title fused the 9/11 anniversary,
# the WTC rebuild and a CIA release into a single case. A jaccard floor
# underneath catches exactly that shape — those bridges score .21-.27 where
# genuine cross-outlet pairs score .31-.45 — without reinstating jaccard as
# the gate.
MIN_JACCARD = .3
# A shared token only identifies an event if it is rare. Anything more common
# than this share of indexed titles is describing one, not naming it.
ANCHOR_MAX_SHARE = .01


def _token_documents(c):
    row = c.execute("SELECT value FROM intel_state WHERE key='intel_token_documents'").fetchone()
    return int(row[0]) if row else 0


def _frequencies(c, words):
    if not words:
        return {}
    marks = ','.join('?' * len(words))
    return dict(c.execute(f'SELECT token,docs FROM intel_token_df WHERE token IN ({marks})',
                          sorted(words)).fetchall())


def _record_tokens(c, words):
    """One indexed title's contribution to the document-frequency table."""
    if not words:
        return
    c.executemany('INSERT INTO intel_token_df VALUES(?,1)'
                  ' ON CONFLICT(token) DO UPDATE SET docs=docs+1', [(w,) for w in sorted(words)])
    c.execute("INSERT INTO intel_state VALUES('intel_token_documents','1')"
              " ON CONFLICT(key) DO UPDATE SET value=CAST(CAST(value AS INTEGER)+1 AS TEXT)")


def anchors(words, frequency, total):
    """The subset of `words` rare enough to name an event rather than describe it.

    A token never seen before is rare by definition. The ceiling never falls
    below one, so a young corpus — where every token is common as a share of
    three documents — still groups instead of refusing everything.
    """
    ceiling = max(1, int(total * ANCHOR_MAX_SHARE))
    return {word for word in words if frequency.get(word, 0) <= ceiling}


def same_event(report, other, rare):
    """Score if these two reports describe one event, else None.

    Each argument is a `(words, fingerprint, publisher)` triple.

    Identical wording is one notification restated, not two reports: an agency
    re-emitting an ongoing alert repeats itself exactly, and does so under a
    fresh uid, so the dedupe path never sees it. That needs no rarity test —
    the words are the same words.

    Anything short of identical from one publisher is refused. Two distinct
    events on a templated feed ("M4.2 - 15 km NNE of ...", "Green earthquake
    (Magnitude ...)") share only boilerplate, and corroboration means two
    outlets agreeing rather than one feed emitting twice; over this corpus that
    distinction is the difference between 4 seismic groupings and 1,720.

    Across two publishers the overlap has to be carried by at least one rare
    anchor, and be a fair share of both titles rather than of the shorter one
    alone — without that floor a short headline bridges unrelated cases.
    """
    words, fingerprint, publisher = report
    other_words, other_fingerprint, other_publisher = other
    if fingerprint == other_fingerprint:
        return 1. if len(words) >= MIN_SHARED_TOKENS else None
    if publisher == other_publisher:
        return None
    shared = words & other_words
    if len(shared) < MIN_SHARED_TOKENS or not shared & rare:
        return None
    if len(shared) / max(1, len(words | other_words)) < MIN_JACCARD:
        return None
    score = len(shared) / max(1, min(len(words), len(other_words)))
    return score if score >= MIN_CONTAINMENT else None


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
        words = tokens(event.title)
        fingerprint = digest(sorted(words))
        eid = digest([event.uid, event.title, event.ts, event.category, meta, event.url])
        latest = c.execute('SELECT id,metadata FROM intel_evidence WHERE uid=? ORDER BY ingested DESC,rowid DESC LIMIT 1', (event.uid,)).fetchone()
        if latest and (latest[0] == eid or json.loads(latest[1]).get('_content_hash')==eid):
            continue
        meta['_content_hash']=eid
        # A source can revert to an earlier wording: retain that later arrival too.
        if c.execute('SELECT 1 FROM intel_evidence WHERE id=?', (eid,)).fetchone():
            eid = uuid.uuid4().hex
        publisher = publisher_of(event)
        story = None
        if latest:
            membership = c.execute('SELECT story_id FROM intel_membership WHERE evidence_id=? AND until IS NULL', (latest[0],)).fetchone()
            story = membership[0] if membership else None
        if story is None:
            candidates = _rows(c, '''SELECT DISTINCT m.story_id, COALESCE(NULLIF(e.title,''),t.title,v.title,'') AS title,
                e.country,e.ts,e.publisher,e.fingerprint FROM intel_evidence e JOIN intel_membership m ON m.evidence_id=e.id
                LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
                LEFT JOIN events v ON v.uid=e.uid WHERE m.until IS NULL AND e.category=? AND e.region=?
                AND e.ts BETWEEN ? AND ? ORDER BY e.ts DESC LIMIT 100''',
                (event.category, event.region, event.ts - 2 * 86400, event.ts + 2 * 86400))
            scores = {}
            rare = anchors(words, _frequencies(c, words), _token_documents(c))
            report = (words, fingerprint, publisher)
            for candidate in candidates:
                if event.country != candidate['country']:
                    continue
                score = same_event(report, (tokens(candidate['title']),
                                            candidate['fingerprint'],
                                            candidate['publisher']), rare)
                if score is not None:
                    scores[candidate['story_id']] = max(score, scores.get(candidate['story_id'], 0))
            ranked = sorted(scores.items(), key=lambda pair: -pair[1])
            if ranked and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= .1):
                story = ranked[0][0]
        if story is None:
            story = uuid.uuid4().hex
            c.execute('INSERT INTO intel_stories VALUES(?,?,?,?,?,?)',
                      (story, ingested, event.category, event.region, event.country,
                       event.title if archive_allowed(event.source) else 'Tracked news event'))
        c.execute('INSERT INTO intel_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (eid, event.uid, ingested, event.ts, event.source, event.category,
                   event.region, event.country, event.title if archive_allowed(event.source) else '',
                   event.url, publisher, fingerprint, json.dumps(meta)))
        c.execute('INSERT INTO intel_membership VALUES(?,?,?,NULL)', (eid, story, ingested))
        _record_tokens(c, words)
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


def regroup(store, log=lambda _m: None):
    """Re-apply the current grouping rule to evidence that is already indexed.

    Retuning the gate only reaches new arrivals: `bootstrap` skips anything
    already in `intel_evidence`, and `store.reconcile_index` repairs the search
    index rather than membership. Without this a corpus indexed under an older
    rule keeps one case per report for ever.

    Merge-only and append-only. No case is split and no story id changes, so
    assessments, watches and saved links survive; each move closes the current
    membership row with `until` and inserts a replacement, exactly as
    `edit_membership` does, leaving the history readable at any past instant.
    """
    with store._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        records = _rows(c, """SELECT e.id,e.publisher,e.category,e.region,e.country,e.ts,e.fingerprint,
            COALESCE(NULLIF(e.title,''),t.title,v.title,'') AS title
            FROM intel_evidence e LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
            LEFT JOIN events v ON v.uid=e.uid ORDER BY e.ingested,e.rowid""")
        # Rebuilt from the corpus rather than trusted: the incremental counter
        # only covers rows indexed since it was introduced.
        frequency = Counter()
        for record in records:
            record['words'] = tokens(record['title'])
            frequency.update(record['words'])
        c.execute('DELETE FROM intel_token_df')
        c.executemany('INSERT INTO intel_token_df VALUES(?,?)', sorted(frequency.items()))
        c.execute("INSERT OR REPLACE INTO intel_state VALUES('intel_token_documents',?)",
                  (str(len(records)),))

        member = dict(c.execute('SELECT evidence_id,story_id FROM intel_membership WHERE until IS NULL'))
        # Evidence an analyst has already ruled on. `edit_membership`'s undo
        # verifies that current membership still matches what the edit wrote and
        # refuses otherwise, so rewriting these would strand every undo.
        edited = set()
        for before, after in c.execute('SELECT before_json,after_json FROM intel_edits WHERE undone IS NULL'):
            edited |= set(json.loads(before)) | set(json.loads(after))
        # Cases carrying a published judgement or an active watch. Moving
        # evidence out of one — or into it — changes what that judgement covers.
        judged = {row[0] for row in c.execute('SELECT DISTINCT story_id FROM intel_assessments')}
        judged |= {row[0] for row in c.execute('SELECT DISTINCT story_id FROM intel_watches')}

        now = time.time()
        moved = skipped_edit = skipped_judged = 0
        buckets = defaultdict(list)
        for record in records:
            key = (record['category'], record['region'], record['country'])
            bucket = buckets[key]
            current = member.get(record['id'])
            if current is None:
                continue                       # never grouped; nothing to move
            if record['id'] in edited:
                skipped_edit += 1
            elif current in judged:
                skipped_judged += 1
            else:
                # This row's own title is counted in `frequency`; discount it so
                # rarity means "how often does anyone else say this", which is
                # what it means at ingest, where the row is not yet indexed.
                rare = anchors(record['words'],
                               {word: frequency[word] - 1 for word in record['words']},
                               len(records))
                scores = {}
                report = (record['words'], record['fingerprint'], record['publisher'])
                for other in bucket:
                    if abs(other['ts'] - record['ts']) > 2 * 86400:
                        continue
                    story = member.get(other['id'])
                    if story is None or story in judged:
                        continue
                    score = same_event(report, (other['words'], other['fingerprint'],
                                                other['publisher']), rare)
                    if score is not None:
                        scores[story] = max(score, scores.get(story, 0))
                ranked = sorted(scores.items(), key=lambda pair: -pair[1])
                # Same ambiguity margin as ingest: a report that fits two cases
                # equally well is left where it is rather than guessed at.
                if (ranked and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= .1)
                        and ranked[0][0] != current):
                    c.execute('UPDATE intel_membership SET until=? WHERE evidence_id=? AND until IS NULL',
                              (now, record['id']))
                    c.execute('INSERT INTO intel_membership VALUES(?,?,?,NULL)',
                              (record['id'], ranked[0][0], now))
                    member[record['id']] = ranked[0][0]
                    moved += 1
            bucket.append(record)
        emptied = c.execute("""SELECT count(*) FROM intel_stories s WHERE NOT EXISTS
            (SELECT 1 FROM intel_membership m WHERE m.story_id=s.id AND m.until IS NULL)""").fetchone()[0]
    log(f'regrouped {moved} of {len(records)} evidence rows;'
        f' {skipped_edit} left to analyst edits, {skipped_judged} in assessed or watched cases;'
        f' {emptied} cases now empty')
    return dict(evidence=len(records), moved=moved, skipped_by_edit=skipped_edit,
                skipped_by_assessment=skipped_judged, stories_emptied=emptied)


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
