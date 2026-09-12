"""Direct acceptance checks. Synthetic data only; no network or live corpus writes."""
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import time
from unittest.mock import patch
from fastapi.testclient import TestClient

from worldmonitor import api, intelligence as intel, workstation as ws
from worldmonitor import snapshot, digest
from worldmonitor.cameo import columns_from_raw
from worldmonitor.config import Config
from worldmonitor.model import Event
from worldmonitor.store import Store
from worldmonitor.official_sources import parse_registered, directory
from worldmonitor.workstation_analytics import analyze, standardized


def check(label,condition):
    print(('PASS ' if condition else 'FAIL ')+label)
    assert condition,label


def rejects(label,fn):
    try: fn()
    except (ValueError,sqlite3.IntegrityError): check(label,True)
    else: check(label,False)


def run():
    with tempfile.TemporaryDirectory() as temp:
        store=Store(Config(data_dir=Path(temp)/'data',archive_max_bytes=1))
        now=time.time()
        def event(title='Agency reports bridge closed',uid='a',source='usgs',raw=None):
            return Event(uid=uid,title=title,ts=now-1000,source=source,category='hazard',region='EUROPE',country='GB',severity=.1,url='https://example.org/'+uid,raw=raw or {})
        with patch('time.time',return_value=now): store.insert_events([event()])
        case=intel.stories(store)[0]['id']; eid=intel.evidence(store,case)[0]['id']
        check('late ingestion excluded from search',not ws.search(store,{'q':'bridge'},now-1)['items'])
        check('retained exact search explains its match','bridge' in ws.search(store,{'q':'bridge'},now+1)['items'][0]['match_reason'])
        with patch('time.time',return_value=now+10):
            claim=ws.append(store,'claim',dict(text='Bridge closed',status='insufficient_evidence',qualification='USGS fixture headline, date and location unverified'),case,dependencies=[eid])
            assessment=ws.append(store,'assessment',dict(text='Possible access disruption',status='insufficient_evidence',qualification='Fixture only; unknown reporting independence'),case,dependencies=[claim['id']])
            delivery=ws.append(store,'delivery',dict(state='published',consumer='sentinel'),dependencies=[assessment['id']])
        check('later derivation excluded from historical case',not ws.case_file(store,case,now+5)['records'])
        check('later graph nodes excluded',all(n['id']!=claim['id'] for n in ws.graph(store,case,now+5)['nodes']))
        check('reporting origins remain unknown',ws.case_file(store,case,now+15)['reporting_origins'] is None)
        with patch('time.time',return_value=now+20): store.insert_events([event('Agency corrects bridge closure report')])
        check('earlier revision retained',len(intel.evidence(store,case,now+21))==2)
        check('future correction excluded from evidence retrieval',len(ws.evidence_detail(store,eid,now+1)['revisions'])==1)
        with patch('time.time',return_value=now+30):
            reviews=ws.correction_reviews(store)
        targets={r['document']['target'] for r in reviews}
        check('correction reaches claim, assessment and delivery',targets=={claim['id'],assessment['id'],delivery['id']})
        check('correction did not rewrite conclusion',ws.records(store,'assessment',at=now+31)[0]['document']['text']=='Possible access disruption')
        with patch('time.time',return_value=now+40):
            followup=ws.append(store,'followup',dict(text='Agency will reopen bridge',status='unknown',due=now+45),case,dependencies=[eid])
        with patch('time.time',return_value=now+50):
            ws.maintenance(store)
            overdue=ws.records(store,'followup')[0]
        check('overdue without evidence remains unknown',overdue['document']['status']=='unknown')
        check('original deadline preserved in version history',ws.records(store,'followup',at=now+41)[0]['id']==followup['id'])
        with patch('time.time',return_value=now+60):
            watch=ws.append(store,'watch',dict(name='Bridge notices',query={'q':'bridge'}))
            ws.evaluate_watches(store)
            count=len(ws.records(store,'watch_update'))
            ws.evaluate_watches(store)
            check('unchanged watch does not notify again',len(ws.records(store,'watch_update'))==count)
            check('watch has no fabricated normalized change',ws.records(store,'watch_update')[0]['document']['normalized_change'] is None)
        rejects('unknown query fields rejected',lambda:ws.validate_query({'sql':'DROP TABLE events'}))
        rejects('uncited supported claim rejected',lambda:ws.append(store,'claim',dict(status='supported',qualification='none')))
        rejects('invalid verdict rejected',lambda:ws.append(store,'claim',dict(status='true',qualification='none')))
        with patch('time.time',return_value=now+100):
            for budget in (128,1200,3000):
                block=ws.briefing(store,budget=budget)
                check('packet budget '+str(budget),block['token_upper_bound']<=budget)
                check('whole block budget '+str(budget),len(json.dumps(block,ensure_ascii=False,separators=(',',':')).encode())<=budget)
                check('packet qualifications retained '+str(budget),all(p['weakness'] and p['context'] and p['status'] for p in block['packets']))
            ws.archive_evidence(store,eid)
            check('protected archive reports pressure',ws.prune_archive(store)['status']=='pressure')
            payloads=list((store.cfg.data_dir/'evidence').glob('*.txt'))
            check('protected payload retained',len(payloads)==1)
            entity=ws.append(store,'entity',dict(text='Agency',aliases=['Agency A'],matching='unresolved'),case)
            relation=ws.append(store,'relationship',dict(source=entity['id'],target=eid,meaning='attributed report',basis='inferred'),case,dependencies=[eid])
            family=ws.append(store,'family',dict(origin='Fixture origin',uncertainty='Attribution only'),case,dependencies=[eid])
            condition=ws.append(store,'condition',dict(terms='reopens',direction='weaken'),case,dependencies=[assessment['id']])
        with patch('time.time',return_value=now+110):
            store.insert_events([event('Agency reopens bridge after review')])
            ws.evaluate_conditions(store)
            check('new matching evidence triggers reassessment',any(r['document'].get('target')==condition['id'] for r in ws.records(store,'review')))
            check('graph preserves inferred relationship meaning',any(e['basis']=='inferred' and e['meaning']=='attributed report' for e in ws.graph(store,case)['edges']))
            check('reporting origins explicit without independence score',ws.case_file(store,case)['reporting_origins']==1)
            store.insert_events([event('Agency expects to reopen harbor by 2026-10-01',uid='dated')])
            ws.extract_followups(store)
            check('dated forecast is distinguished from promise',any(r['document'].get('type')=='forecast' for r in ws.records(store,'followup')))
        check('historical actor names are not codes',columns_from_raw({'actor1':'UNITED KINGDOM','actor2':'FRANCE'})[-2:]==(None,None))
        check('actual actor codes captured',columns_from_raw({'actor1_code':'GBR','actor2_code':'FRA'})[-2:]==('GBR','FRA'))
        check('zero variance yields no invented statistic',standardized(10,[1]*7) is None)
        check('missing baseline yields no invented statistic',standardized(10,[None]*7) is None)
        check('missing amplification collection remains unknown',all(x['ratio'] is None for x in analyze(store,'amplification',now+100)['items']))
        check('hazard/media divergence retains caveat','does not prove' in analyze(store,'divergence',now+100)['qualification'])
        check('new source candidates stay disabled',all(not s['enabled'] for s in directory(store) if s['status']=='not_validated'))
        with patch('time.time',return_value=now+120):
            block=ws.briefing(store,budget=3000)
            with patch('worldmonitor.snapshot.build',return_value={'case_briefing':block}):
                snapshot.write(store,store.cfg)
            published=ws.records(store,'delivery')[0]
            check('successful atomic publication recorded',published['document']['state']=='published')
            check('publication does not imply acknowledgement',not ws.records(store,'acknowledgement'))
            receipt=ws.acknowledge(store,published['logical_id'],'synthetic sentinel','fixture receipt; not actual consumption')
            check('explicit receipt recorded separately',receipt['kind']=='acknowledgement')
            reduced=digest.build({'schema_version':5,'case_briefing':block},now=now+120)
            check('digest keeps case packet qualifications unchanged',reduced['case_briefing']==block)
            with patch('worldmonitor.snapshot.build',return_value={'case_briefing':block}),patch('worldmonitor.snapshot.os.replace',side_effect=OSError('fixture failed write')):
                try: snapshot.write(store,store.cfg)
                except OSError: pass
                else: check('failed publication raises',False)
            failed=ws.records(store,'delivery')[0]
            check('failed atomic write is not marked published',failed['document']['state']=='prepared')
            rejects('prepared delivery cannot be acknowledged',lambda:ws.acknowledge(store,failed['logical_id'],'sentinel','receipt'))
        kev={'vulnerabilities':[{'cveID':'CVE-2026-0001','dateAdded':'2026-01-01','vulnerabilityName':'Fixture issue'}]}
        check('official structured parser retains attribution',parse_registered(json.dumps(kev).encode(),'cisa_kev')[0].raw['attribution']=='CISA')
        rejects('malformed official feed rejected',lambda:parse_registered(b'<bad','parliament'))
        with store._conn() as c:
            try: c.execute('UPDATE ws_records SET document=? WHERE id=?',('{}',claim['id']))
            except sqlite3.IntegrityError: immutable=True
            else: immutable=False
        check('derivations immutable in SQLite',immutable)
        restored=Path(temp)/'backup';ws.backup(store,restored)
        check('backup manifest and SQLite integrity verified',ws.verify_backup(restored))
        restored_store=Store(Config(data_dir=restored))
        check('restored evidence matches original',intel.evidence(restored_store,case,now+100)==intel.evidence(store,case,now+100))
        check('restored claims and history match',ws.records(restored_store,at=now+100)==ws.records(store,at=now+100))
        second=Store(store.cfg)
        check('migration restart does not duplicate search hits',len(ws.search(second,{'q':'bridge'},now+100)['items'])==2)
        prior=api._store;api._store=store
        try:
            with TestClient(api.app) as client:
                check('case API available',client.get('/api/workstation/v1/cases/'+case).status_code==200)
                check('workstation packaged locally',client.get('/workstation/').status_code==200)
                check('legacy research remains available',client.get('/research').status_code==200)
                check('bad search bounds rejected',client.get('/api/workstation/v1/search?limit=0').status_code==422)
                check('cross-origin mutation rejected',client.post('/api/workstation/v1/records',json={'kind':'watch','document':{'name':'x','query':{}}},headers={'Origin':'https://evil.example'}).status_code==403)
                check('delivery cannot be forged through analyst API',client.post('/api/workstation/v1/records',json={'kind':'delivery','document':{}}).status_code==400)
                check('read-only consumer cannot acknowledge',client.post('/api/workstation/v1/acknowledgements',json={}).status_code==404)
        finally: api._store=prior


if __name__=='__main__': run()
