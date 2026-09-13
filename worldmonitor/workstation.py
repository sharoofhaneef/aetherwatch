"""Local case files, exact retrieval, append-only memory and bounded delivery.

No models, network calls or publication occur on read. All historical reads use
arrival AND derivation cutoffs. Unknown reporting origins stay unknown.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import time
import uuid

from . import intelligence as intel

VERDICTS = {'supported','partially_supported','contradicted','disputed','insufficient_evidence'}
FOLLOWUP_STATES = {'supported','partial','delayed','withdrawn','disputed','unknown'}
KINDS = {'claim','assessment','entity','relationship','followup','condition','family','watch','watch_update','review','delivery','acknowledgement','case_retention'}


def instant(at=None):
    value = time.time() if at is None else float(at)
    if not math.isfinite(value):
        raise ValueError('A finite knowledge cutoff is required')
    return value


def rows(c, sql, args=()):
    cursor=c.execute(sql,args)
    return [dict(zip([d[0] for d in cursor.description],row)) for row in cursor]


def records(store, kind=None, case_id=None, at=None, limit=200):
    when=instant(at)
    terms=['a.created<=?', 'NOT EXISTS (SELECT 1 FROM ws_records b WHERE b.logical_id=a.logical_id AND b.created<=? AND (b.created>a.created OR (b.created=a.created AND b.rowid>a.rowid)))']
    args=[when,when]
    for key,value in [('kind',kind),('case_id',case_id)]:
        if value is not None:
            if key=='case_id':
                terms.append('''(a.case_id=? OR a.id IN (WITH RECURSIVE attached(id) AS (
                  SELECT e.id FROM intel_membership m JOIN intel_evidence e ON e.id=m.evidence_id
                    WHERE m.story_id=? AND m.since<=? AND (m.until IS NULL OR m.until>?) AND e.ingested<=?
                  UNION SELECT d.child FROM ws_dependencies d JOIN attached t ON d.parent=t.id WHERE d.created<=?)
                  SELECT id FROM attached))''')
                args.extend([value,value,when,when,when,when])
            else:
                terms.append(f'a.{key}=?'); args.append(value)
    if case_id is not None and kind is None:
        terms.append("a.kind NOT IN ('delivery','acknowledgement','watch','watch_update')")
    with store._conn() as c:
        result=rows(c,'SELECT a.* FROM ws_records a WHERE '+' AND '.join(terms)+' ORDER BY created DESC,rowid DESC LIMIT ?',(*args,min(limit,1000)))
    for item in result:
        item['document']=json.loads(item['document'])
    return result


def _exists(c, identifier, at):
    return (c.execute('SELECT 1 FROM intel_evidence WHERE id=? AND ingested<=?',(identifier,at)).fetchone()
            or c.execute('SELECT 1 FROM ws_records WHERE id=? AND created<=?',(identifier,at)).fetchone()
            or c.execute('SELECT 1 FROM intel_assessments WHERE id=? AND created<=?',(identifier,at)).fetchone())


def append(store, kind, document, case_id=None, logical_id=None, dependencies=(), event_time=None):
    if kind not in KINDS:
        raise ValueError('Unknown record kind')
    now=instant(); identifier=uuid.uuid4().hex
    dependencies=sorted(set(dependencies))
    if len(dependencies)>500:
        raise ValueError('At most 500 dependencies per record')
    if kind in {'claim','assessment'}:
        if document.get('status') not in VERDICTS:
            raise ValueError('Use a qualified verification status')
        if not document.get('qualification'):
            raise ValueError('A source/scope/date qualification is required')
        if document['status']!='insufficient_evidence' and not dependencies:
            raise ValueError('An evidence-based verdict needs cited dependencies')
    if kind=='followup':
        if document.get('status','unknown') not in FOLLOWUP_STATES:
            raise ValueError('Unknown follow-up status')
        if document.get('status','unknown')!='unknown' and not dependencies:
            raise ValueError('A follow-up outcome requires evidence')
        document=dict(document,status=document.get('status','unknown'))
        if document.get('due') is not None:
            if not isinstance(document['due'],(int,float)):
                raise ValueError('Deadline must be a finite Unix timestamp')
            instant(document['due'])
    if kind=='condition':
        if document.get('direction') not in {'strengthen','weaken'} or not document.get('terms') or not isinstance(document['terms'],str):
            raise ValueError('Conditions require terms and strengthen/weaken direction')
    if kind=='family' and not document.get('origin'):
        raise ValueError('A reporting family requires an attributed origin; otherwise leave it unknown')
    if kind in {'relationship','family','condition'} and not dependencies:
        raise ValueError('Cite the evidence or assessment for this connection')
    if kind=='relationship' and (not document.get('meaning') or document.get('basis') not in {'direct','extracted','inferred'}):
        raise ValueError('Relationships require explicit meaning and basis')
    if kind=='relationship' and (not document.get('source') or not document.get('target')):
        raise ValueError('Relationships require explicit source and target identifiers')
    if kind=='watch':
        validate_query(document.get('query',{}))
        if not str(document.get('name','')).strip():
            raise ValueError('A watch needs a name')
    encoded=json.dumps(document,ensure_ascii=False,allow_nan=False)
    if len(encoded.encode())>100000:
        raise ValueError('Record is too large')
    with store._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if case_id and not c.execute('SELECT 1 FROM intel_stories WHERE id=? AND created<=?',(case_id,now)).fetchone():
            raise ValueError('Case not found')
        if logical_id:
            old=c.execute('SELECT kind,case_id FROM ws_records WHERE logical_id=? ORDER BY created DESC,rowid DESC LIMIT 1',(logical_id,)).fetchone()
            if not old or tuple(old)!=(kind,case_id):
                raise ValueError('Version must retain the original kind and case')
        for dependency in dependencies:
            if not _exists(c,dependency,now):
                raise ValueError('Dependency is unavailable: '+dependency)
        if kind=='relationship':
            for endpoint in (document['source'],document['target']):
                if not _exists(c,endpoint,now) and not c.execute('SELECT 1 FROM intel_stories WHERE id=? AND created<=?',(endpoint,now)).fetchone():
                    raise ValueError('Relationship endpoint is unavailable')
        c.execute('INSERT INTO ws_records VALUES(?,?,?,?,?,?,?)',(identifier,logical_id or identifier,kind,case_id,now,event_time,encoded))
        c.executemany('INSERT INTO ws_dependencies VALUES(?,?,?)',[(d,identifier,now) for d in dependencies])
    return dict(id=identifier,logical_id=logical_id or identifier,created=now,kind=kind,case_id=case_id,document=document)


def validate_query(query):
    allowed={'q','category','region','country','source'}
    if not isinstance(query,dict) or set(query)-allowed:
        raise ValueError('Query fields: q, category, region, country, source')
    if any(not isinstance(v,str) or len(v)>200 for v in query.values()):
        raise ValueError('Query fields must be text of at most 200 characters')
    return query


def search(store, query=None, at=None, limit=50, offset=0):
    query=validate_query(query or {}); when=instant(at)
    if not 1<=limit<=100 or not 0<=offset<=100000:
        raise ValueError('Invalid pagination')
    terms=['e.ingested<=?','m.since<=?','(m.until IS NULL OR m.until>?)']
    args=[when,when,when]; join=''
    words=re.findall(r'\w+',query.get('q',''),re.UNICODE)
    if query.get('q') and not words:
        return dict(items=[],next_offset=None,known_at=when,scope='Available retained text')
    if words:
        join='JOIN ws_fts f ON f.evidence_id=e.id'
        terms.append('ws_fts MATCH ?'); args.append(' AND '.join('"'+w+'"' for w in words))
    for key in ('category','region','country','source'):
        if query.get(key):
            terms.append('e.'+key+'=?');args.append(query[key])
    order='' if words else 'ORDER BY e.ingested DESC,e.id'
    with store._conn() as c:
        result=rows(c,f'''SELECT e.id,e.uid,e.title,e.source,e.category,e.region,e.country,e.ingested,e.ts,m.story_id,
            COALESCE(NULLIF(e.title,''),t.title,'Original text unavailable') AS preview
            FROM intel_evidence e {join} JOIN intel_membership m ON m.evidence_id=e.id
            LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
            WHERE {' AND '.join(terms)} {order} LIMIT ? OFFSET ?''',(*args,limit+1,offset))
    for item in result:
        item['match_reason']='Exact retained-text terms: '+', '.join(words) if words else 'Structured filters / arrival order'
        item['evidence_strength']='not_assessed'
    return dict(items=result[:limit],next_offset=offset+limit if len(result)>limit else None,known_at=when,
                scope='Available retained text only; missing or expired text is not searched',semantic_retrieval=False,
                ordering='Unranked exact-term index order' if words else 'Most recent arrival first')


def evidence_detail(store, evidence_id, at=None):
    when=instant(at)
    with store._conn() as c:
        memberships=rows(c,'''SELECT story_id FROM intel_membership WHERE evidence_id=? AND since<=?
          AND (until IS NULL OR until>?)''',(evidence_id,when,when))
    if not memberships:
        raise ValueError('Evidence unavailable at this cutoff')
    with store._conn() as c:
        available=rows(c,'''SELECT e.*,COALESCE(NULLIF(e.title,''),t.title,'') AS available_title,
          EXISTS(SELECT 1 FROM events v WHERE v.uid=e.uid AND v.ingested<=?) AS original_in_store
          FROM intel_evidence e LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
          WHERE e.id=? AND e.ingested<=?''',(when,evidence_id,when))
    record=_hydrate(available[0]) if available else None
    if not record:
        raise ValueError('Evidence unavailable at this cutoff')
    record['analysis_scope']='headline' if record['title']!='Original headline unavailable; source reference retained' else 'metadata'
    record['case_id']=memberships[0]['story_id']
    with store._conn() as c:
        revisions=rows(c,'SELECT id,ingested,ts FROM intel_evidence WHERE uid=? AND ingested<=? ORDER BY ingested,rowid',(record['uid'],when))
    record['revisions']=revisions
    record['reporting_origin']='unknown'
    return record


def _hydrate(record):
    from .source_registry import archive_allowed
    title=record.pop('available_title')
    if not archive_allowed(record['source']) and intel.digest(sorted(intel.tokens(title)))!=record['fingerprint']:
        title=''
    record['title']=title or 'Original headline unavailable; source reference retained'
    record['metadata']=json.loads(record['metadata']);record['metadata'].pop('_content_hash',None)
    record['excerpt_archived']=archive_allowed(record['source'])
    return record


def case_file(store, case_id, at=None, offset=0, limit=50):
    when=instant(at)
    # Fetch only a bounded timeline page. Assessments are saved derivations,
    # never freshly recomputed and presented as if they existed in a replay.
    with store._conn() as c:
        found=rows(c,'''SELECT e.*,m.since AS membership_known_at,
          COALESCE(NULLIF(e.title,''),t.title,'') AS available_title,
          EXISTS(SELECT 1 FROM events v WHERE v.uid=e.uid AND v.ingested<=?) AS original_in_store
          FROM intel_membership m JOIN intel_evidence e ON e.id=m.evidence_id
          LEFT JOIN intel_retained_text t ON t.evidence_id=e.id
          WHERE m.story_id=? AND e.ingested<=? AND m.since<=? AND (m.until IS NULL OR m.until>?)
          ORDER BY e.ingested DESC,e.rowid DESC LIMIT ? OFFSET ?''',(when,case_id,when,when,when,limit+1,offset))
        history=rows(c,'SELECT * FROM intel_assessments WHERE story_id=? AND created<=? ORDER BY created DESC LIMIT 30',(case_id,when))
    if not found and offset==0:
        raise ValueError('Case unavailable at this cutoff')
    timeline=[_hydrate(r) for r in found[:limit]]
    memory=records(store,case_id=case_id,at=when)
    for a in history:
        a['document']=json.loads(a['document'])
    origins=[r for r in memory if r['kind']=='family']
    lead=timeline[0] if timeline else {}
    return dict(id=case_id,known_at=when,title=lead.get('title','Case'),
                what_happened=lead.get('title','No evidence on this page'),
                what_changed='Latest recorded source statement; inspect revisions for changes.',
                evidence=timeline,next_offset=offset+limit if len(found)>limit else None,
                assessments=history,records=memory,reporting_origins=len({r['document']['origin'] for r in origins}) if origins else None,
                uncertainty='Source statements are attributed reports. Official attribution is not automatic confirmation. Unknown origins do not count as independent corroboration.',
                freshness=dict(latest_arrival=lead.get('ingested'),age_seconds=max(0,time.time()-lead.get('ingested',time.time())),status='unverified'),
                next_developments=[r for r in memory if r['kind'] in {'followup','condition'}])


def graph(store, case_id, at=None, limit=500):
    when=instant(at); limit=max(2,min(500,limit))
    case=case_file(store,case_id,when,limit=min(100,limit-1))
    nodes=[dict(id=case_id,type='case',label=case['title'])]; edges=[]
    for evidence in case['evidence'][:limit-1]:
        nodes.append(dict(id=evidence['id'],type='evidence',label=evidence['title']))
        edges.append(dict(source=evidence['id'],target=case_id,meaning='case membership',basis='direct',known_at=evidence['membership_known_at'],evidence_ids=[evidence['id']]))
    ids={n['id'] for n in nodes}
    for item in case['records']:
        if len(nodes)>=limit: break
        nodes.append(dict(id=item['id'],type=item['kind'],label=item['document'].get('text') or item['document'].get('meaning') or item['kind']))
        ids.add(item['id'])
    with store._conn() as c:
        deps=rows(c,'''SELECT d.* FROM ws_dependencies d JOIN ws_records r ON r.id=d.child
            WHERE r.case_id=? AND d.created<=? AND r.created<=? ORDER BY d.created DESC LIMIT 1000''',(case_id,when,when))
    for d in deps:
        if d['parent'] in ids and d['child'] in ids:
            edges.append(dict(source=d['parent'],target=d['child'],meaning='cited dependency',basis='direct',known_at=d['created'],evidence_ids=[d['parent']]))
    for record in case['records']:
        if record['kind']=='relationship':
            doc=record['document']
            if doc.get('source') in ids and doc.get('target') in ids:
                edges.insert(0,dict(source=doc['source'],target=doc['target'],meaning=doc['meaning'],basis=doc['basis'],known_at=record['created'],evidence_ids=[d['parent'] for d in deps if d['child']==record['id']]))
    return dict(nodes=nodes,edges=edges[:500-len(nodes)],known_at=when,
                bounded=True,more_evidence=case['next_offset'] is not None,
                legend='Edges are documented membership or citations; connectivity and prominence do not establish truth, danger or causation.')


def graph_overview(store,query=None,at=None,limit=200):
    """Cases are overview clusters; opening one expands evidence on demand."""
    when=instant(at);query=validate_query(query or {})
    found=search(store,query,when,limit=100)
    clusters={}
    for evidence in found['items']:
        cluster=clusters.setdefault(evidence['story_id'],dict(id=evidence['story_id'],type='case',label=evidence['preview'],matching_evidence_on_page=0))
        cluster['matching_evidence_on_page']+=1
    nodes=list(clusters.values())[:min(limit,100)]
    return dict(nodes=nodes,edges=[],known_at=when,bounded=True,more_evidence=found['next_offset'] is not None,
                legend='Each case is a cluster. Select a case to expand documented evidence. Counts apply to the current search page, not importance or certainty.')


# One pass may mark at most this many conclusions for review. Not a tuning knob:
# it is the backstop for the amplification described below, so that a shape
# nobody predicted cannot spend an hour writing records before anyone notices.
REVIEW_CAP = 500


def correction_reviews(store):
    """Transitive review markers; corrections do not reverse assessments.

    A review marker is an *output* of this pass, so it must never become an
    input to it. It used to: `append` writes a dependency edge from each cited
    parent to the new record, so every marker this pass created became an edge
    the next pass walked. When the same wire story was revised twice, the
    closure from the second correction reached every marker the first had
    created, and marked each of them in turn.

    Measured on this corpus before the guard below: 83 corrections, of which six
    had closures of 62,023 / 62,022 / 13,990 / 13,989 / 160 / 18, for 152,202
    targets in a single pass. Two uids with four evidence rows apiece were the
    whole trigger. The record count went from 39 markers on one day to 76,147 the
    next, and it doubled every run - `maintenance` took over thirty minutes and
    exhausted memory before finishing.

    So the walk skips `review` records entirely. They are markers about other
    records, never subjects in their own right, and excluding them is what makes
    the pass converge instead of compound.
    """
    with store._conn() as c:
        corrections=rows(c,'''SELECT a.id AS old,b.id AS new,b.ingested FROM intel_evidence a
          JOIN intel_evidence b ON a.uid=b.uid AND (b.ingested>a.ingested OR (b.ingested=a.ingested AND b.rowid>a.rowid))
          WHERE NOT EXISTS (SELECT 1 FROM intel_evidence x WHERE x.uid=a.uid AND x.rowid>a.rowid AND x.rowid<b.rowid)
          ORDER BY b.ingested DESC''')
        # Hoisted: it never depended on the correction, so the old placement
        # re-read and re-parsed the whole assessment table once per correction.
        legacy=rows(c,'SELECT id,story_id,document FROM intel_assessments WHERE created<=?',(time.time(),))
    cited={}
    for assessment in legacy:
        for evidence_id in json.loads(assessment['document']).get('evidence_ids',[]):
            cited.setdefault(evidence_id,[]).append(assessment['id'])

    created=[]
    for correction in corrections:
        with store._conn() as c:
            affected=[r[0] for r in c.execute('''WITH RECURSIVE affected(id) AS (
              SELECT d.child FROM ws_dependencies d
                JOIN ws_records r ON r.id=d.child AND r.kind<>'review'
               WHERE d.parent=?
              UNION
              SELECT d.child FROM ws_dependencies d
                JOIN ws_records r ON r.id=d.child AND r.kind<>'review'
                JOIN affected a ON d.parent=a.id)
              SELECT id FROM affected''',(correction['old'],))]
        affected.extend(cited.get(correction['old'],[]))
        for target in set(affected):
            if len(created)>=REVIEW_CAP:
                # Said out loud rather than trimmed quietly: a pass that stopped
                # early has left conclusions unmarked, and silence about that is
                # the same error as an empty panel reading as an all-clear.
                print(f'correction_reviews: stopped at the {REVIEW_CAP}-marker cap; '
                      f'later corrections were not examined this pass', flush=True)
                return created
            key=correction['new']+':'+target
            with store._conn() as c:
                exists=c.execute("SELECT 1 FROM ws_records WHERE kind='review' AND json_extract(document,'$.key')=?",(key,)).fetchone()
            if exists: continue
            case=evidence_detail(store,correction['new'])['case_id']
            created.append(append(store,'review',dict(key=key,target=target,old_evidence=correction['old'],new_evidence=correction['new'],status='needs_review',text='Cited evidence was revised. Review the conclusion; no automatic reversal.'),case,dependencies=[target,correction['new']]))
    return created


def worker_health(store, at=None):
    when=instant(at)
    with store._conn() as c:
        runs=rows(c,'SELECT * FROM ws_worker_runs WHERE started<=? ORDER BY started DESC LIMIT 1',(when,))
    if not runs: return dict(status='not_running',last_finished=None,checks_run_only_with_worker=True)
    run=runs[0]
    finished=run['finished'] if run['finished'] and run['finished']<=when else None
    return dict(status='error' if finished and run['error'] else 'recent' if finished and when-finished<180 else 'stale',last_finished=finished,error=run['error'] if finished else None,checks_run_only_with_worker=True)


def maintenance(store):
    now=instant()
    with store._conn() as c:
        run=c.execute('INSERT INTO ws_worker_runs(started) VALUES(?)',(now,)).lastrowid
    error=None
    try:
        correction_reviews(store)
        extract_followups(store)
        evaluate_conditions(store)
        for item in records(store,'followup',limit=1000):
            doc=item['document']; due=doc.get('due')
            if due is not None and due<=now and doc.get('checked_due')!=due:
                updated=dict(doc,checked_due=due,last_checked=now)
                if doc.get('status','unknown')=='unknown':
                    updated.update(status='unknown',outcome='Deadline passed; no verified outcome evidence recorded.')
                append(store,'followup',updated,item['case_id'],item['logical_id'],dependencies=[item['id']])
        evaluate_watches(store)
        prune_archive(store)
    except Exception as exc:
        error=type(exc).__name__+': '+str(exc)
        raise
    finally:
        with store._conn() as c:
            c.execute('UPDATE ws_worker_runs SET finished=?,error=? WHERE id=?',(instant(),error,run))


def extract_followups(store):
    """Strict dated source wording creates an attributed expectation, not a fact."""
    from datetime import datetime, timezone
    with store._conn() as c:
        previous=c.execute("SELECT value FROM intel_state WHERE key='ws_followup_cursor'").fetchone()
        cursor=int(previous[0]) if previous else 0
        candidates=rows(c,'''SELECT e.rowid AS sequence,e.* FROM intel_evidence e
          WHERE e.rowid>? ORDER BY e.rowid LIMIT 1000''',(cursor,))
    pattern=re.compile(r'(?P<actor>[\w -]{2,80}) (?P<verb>will|expects to) (?P<action>[^.!?]{3,200}?) by (?P<date>\d{4}-\d{2}-\d{2})\b',re.I)
    for evidence in candidates:
        match=pattern.search(evidence['title'])
        if match and not re.search(r'\b(not|denies|denied|might|may|could|if)\b',match.group(),re.I):
            try:
                due=datetime.fromisoformat(match['date']).replace(tzinfo=timezone.utc).timestamp()+86399
                case=evidence_detail(store,evidence['id'])['case_id']
                with store._conn() as c:
                    duplicate=c.execute("SELECT 1 FROM ws_records WHERE kind='followup' AND json_extract(document,'$.extracted_from')=?",(evidence['id'],)).fetchone()
                if not duplicate:
                    append(store,'followup',dict(text=match.group(),actor=match['actor'],type='forecast' if match['verb'].lower()=='expects to' else 'attributed_expected_development',
                        status='unknown',due=due,extracted_from=evidence['id'],extraction='deterministic dated headline pattern',
                        qualification='Source wording only; confirm actor, deadline and whether this is a promise before relying on it.'),case,dependencies=[evidence['id']])
            except ValueError: pass
        with store._conn() as c:
            c.execute("INSERT OR REPLACE INTO intel_state VALUES('ws_followup_cursor',?)",(str(evidence['sequence']),))


def evaluate_conditions(store):
    for condition in records(store,'condition',limit=1000):
        result=search(store,{'q':condition['document']['terms']},limit=100)
        for evidence in result['items']:
            if evidence['ingested']<=condition['created']: continue
            if condition['case_id'] and evidence['story_id']!=condition['case_id']: continue
            key='condition:'+condition['id']+':'+evidence['id']
            with store._conn() as c:
                exists=c.execute("SELECT 1 FROM ws_records WHERE kind='review' AND json_extract(document,'$.key')=?",(key,)).fetchone()
            if not exists:
                append(store,'review',dict(key=key,target=condition['id'],status='needs_review',direction=condition['document']['direction'],
                    matched_evidence=evidence['id'],text='New evidence matches an assessment condition. Reassess its meaning; a text match is not confirmation.'),
                    condition['case_id'],dependencies=[condition['id'],evidence['id']])


def evaluate_watches(store):
    from .workstation_analytics import watch_series
    for watch in records(store,'watch',limit=1000):
        if watch['document'].get('enabled',True) is False: continue
        result=search(store,watch['document']['query'],limit=100)
        ids=sorted(r['id'] for r in result['items'])
        signature=query_signature(store,watch['document']['query'])
        fingerprint=signature['fingerprint']
        prior=[r for r in records(store,'watch_update',limit=1000) if r['document'].get('watch_id')==watch['logical_id']]
        if not prior or prior[0]['document'].get('fingerprint')!=fingerprint:
            series=watch_series(store,watch['document']['query'])
            append(store,'watch_update',dict(watch_id=watch['logical_id'],fingerprint=fingerprint,count=signature['count'],count_is_lower_bound=False,
                evidence_ids=ids,normalized_change=None,source_series=series,status='material_evidence_change' if prior else 'initial',
                qualification='Matching retained evidence changed; rate change is unknown without complete source-specific collection denominators.'),dependencies=ids+[watch['id']])


def query_signature(store,query):
    """Aggregate the complete match set, not merely the visible first page."""
    query=validate_query(query);when=instant();join=''
    filters=['e.ingested<=?','m.since<=?','(m.until IS NULL OR m.until>?)'];args=[when,when,when]
    words=re.findall(r'\w+',query.get('q',''))
    if words:
        join='JOIN ws_fts f ON f.evidence_id=e.id';filters.append('ws_fts MATCH ?');args.append(' AND '.join('"'+w+'"' for w in words))
    elif query.get('q'):return dict(count=0,fingerprint=hashlib.sha256(b'').hexdigest())
    for key in ('category','region','country','source'):
        if query.get(key):filters.append('e.'+key+'=?');args.append(query[key])
    count=0;checksum=0
    with store._conn() as c:
        for eid,since in c.execute(f'''SELECT e.id,m.since FROM intel_evidence e {join}
          JOIN intel_membership m ON m.evidence_id=e.id WHERE {' AND '.join(filters)}''',args):
            # Order-independent full-set fingerprint; each evidence has one
            # membership at a cutoff. New reports beyond page one are included.
            checksum^=int.from_bytes(hashlib.sha256(f'{eid}:{since}'.encode()).digest(),'big');count+=1
    return dict(count=count,fingerprint=f'{count}:{checksum:064x}')


def briefing(store, at=None, budget=1200):
    when=instant(at)
    if not 128<=budget<=16000: raise ValueError('Budget must be 128 to 16000 tokens')
    # UTF-8 bytes are a conservative bound for byte-based model tokenizers.
    # Full packets are included or omitted, never trimmed.
    packets=[]; candidates=[]
    def block_for(items):
        block=dict(version=1,known_at=when,budget_tokens=budget,token_upper_bound=0,packets=items)
        for _ in range(3):
            block['token_upper_bound']=len(json.dumps(block,ensure_ascii=False,separators=(',',':')).encode())
        return block
    for review in records(store,'review',at=when,limit=30):
        candidates.append((0,review['case_id'],'correction to cited evidence'))
    for update in records(store,'watch_update',at=when,limit=30):
        for eid in update['document'].get('evidence_ids',[])[:2]:
            try: candidates.append((1,evidence_detail(store,eid,when)['case_id'],'saved-query update'))
            except ValueError: pass
    for item in search(store,at=when,limit=10)['items']:
        candidates.append((2,item['story_id'],'recent development outside saved queries'))
    seen=set(); allowance=0
    for priority,case_id,reason in sorted(candidates,key=lambda r:r[0]):
        if not case_id or case_id in seen or (priority==2 and allowance>=2): continue
        seen.add(case_id)
        try: case=case_file(store,case_id,when,limit=3)
        except ValueError: continue  # A later reversible merge may empty this case.
        evidence_ids=[e['id'] for e in case['evidence']]
        packet=dict(case_id=case_id,what_changed=case['what_happened'],context='Attributed source statement; not independently verified.',supporting_evidence=evidence_ids,
                    contrary_evidence=[],status='insufficient_evidence',weakness='Contrary evidence and reporting independence have not been exhaustively assessed.',
                    freshness=case['freshness'],selection_reason=reason,open_questions=['Has the underlying report been independently verified?'],
                    retrieval='/api/workstation/v1/cases/'+case_id+'?at='+str(when))
        if block_for(packets+[packet])['token_upper_bound']<=budget:
            packets.append(packet)
            if priority==2: allowance+=1
    return block_for(packets)


def acknowledge(store, delivery_id, consumer, receipt):
    """Operator-imported consumer receipt, never inferred from publication."""
    if not consumer or not receipt:
        raise ValueError('An identified consumer and explicit receipt are required')
    with store._conn() as c:
        delivery=c.execute("SELECT id,document FROM ws_records WHERE logical_id=? AND kind='delivery' ORDER BY created DESC,rowid DESC LIMIT 1",(delivery_id,)).fetchone()
    if not delivery or json.loads(delivery[1]).get('state')!='published':
        raise ValueError('No published packet with this identifier')
    return append(store,'acknowledgement',dict(delivery_id=delivery_id,consumer=consumer,receipt=receipt),dependencies=[delivery[0]])


def archive_status(store):
    root=store.cfg.data_dir/'evidence'
    used=sum(p.stat().st_size for p in root.glob('*.txt')) if root.exists() else 0
    cap=store.cfg.archive_max_bytes
    return dict(bytes=used,max_bytes=cap,max_days=store.cfg.archive_days,status='pressure' if used>=cap else 'ok',
                policy='Referenced evidence is protected. Raw-event retention is independent. Only permitted text is archived.')


def archive_evidence(store, evidence_id):
    from .source_registry import archive_allowed
    evidence=evidence_detail(store,evidence_id)
    if not archive_allowed(evidence['source']):
        raise ValueError('Source permission does not allow archiving this text')
    content=evidence['title'].encode('utf-8'); digest=hashlib.sha256(content).hexdigest()
    root=store.cfg.data_dir/'evidence';root.mkdir(exist_ok=True)
    path=root/(digest+'.txt')
    if not path.exists():
        with path.open('xb') as f: f.write(content)
    with store._conn() as c:
        c.execute('INSERT OR IGNORE INTO ws_documents VALUES(?,?,?,?,?,?,?)',(evidence_id,digest,'headline',path.name,len(content),instant(),'Source registry archive permission; attribution retained'))
    return archive_status(store)


def prune_archive(store):
    now=instant(); root=store.cfg.data_dir/'evidence'; deleted=0
    with store._conn() as c:
        docs=rows(c,'''SELECT d.* FROM ws_documents d WHERE NOT EXISTS
          (SELECT 1 FROM ws_archive_events a WHERE a.evidence_id=d.evidence_id AND a.action='expired') ORDER BY archived''')
        for doc in docs:
            pressure=archive_status(store)['status']=='pressure'
            if not pressure and now-doc['archived']<=store.cfg.archive_days*86400: continue
            # All retained case memberships are protected, along with all explicit
            # dependencies, including old memberships and delivered records.
            if c.execute('SELECT 1 FROM intel_membership WHERE evidence_id=?',(doc['evidence_id'],)).fetchone() or c.execute('SELECT 1 FROM ws_dependencies WHERE parent=?',(doc['evidence_id'],)).fetchone(): continue
            c.execute('INSERT INTO ws_archive_events VALUES(?,?,?)',(doc['evidence_id'],now,'expired'))
            other=c.execute('''SELECT 1 FROM ws_documents d WHERE content_hash=? AND NOT EXISTS
               (SELECT 1 FROM ws_archive_events a WHERE a.evidence_id=d.evidence_id AND a.action='expired')''',(doc['content_hash'],)).fetchone()
            if not other:
                path=root/(doc['content_hash']+'.txt')
                path.unlink(missing_ok=True);deleted+=1
    return dict(archive_status(store),deleted=deleted)


def backup(store, destination):
    """Consistent SQLite copy with archive payloads; caller owns destination."""
    import shutil
    destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    with store._conn() as source, sqlite3.connect(destination/'events.db') as target:
        source.backup(target)
        if target.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
            raise ValueError('Backup integrity check failed')
    archive=store.cfg.data_dir/'evidence'
    if archive.exists(): shutil.copytree(archive,destination/'evidence')
    hashes={str(p.relative_to(destination)):hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.rglob('*') if p.is_file()}
    (destination/'manifest.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    return hashes


def verify_backup(destination):
    destination=Path(destination)
    hashes=json.loads((destination/'manifest.json').read_text(encoding='utf-8'))
    for name,expected in hashes.items():
        path=(destination/name).resolve()
        if not path.is_relative_to(destination.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError('Backup content hash mismatch')
    with sqlite3.connect(destination/'events.db') as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Database integrity check failed')
        for digest,scope in c.execute('''SELECT content_hash,scope FROM ws_documents d WHERE NOT EXISTS
          (SELECT 1 FROM ws_archive_events e WHERE e.evidence_id=d.evidence_id AND action='expired')'''):
            content=destination/'evidence'/(digest+'.txt')
            if not content.is_file() or hashlib.sha256(content.read_bytes()).hexdigest()!=digest:
                raise ValueError('Evidence archive does not match the database backup')
    return True
