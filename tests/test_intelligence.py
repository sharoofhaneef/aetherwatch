"""Behavior checks for local intelligence; all evidence here is synthetic."""
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from worldmonitor import api, intelligence as intel
from worldmonitor.collectors.uk import parse_fuel, parse_floods, parse_ons
from worldmonitor.config import Config
from worldmonitor.intel_patterns import patterns
from worldmonitor.model import Event, Observation, Series
from worldmonitor.source_registry import coverage, record_run
from worldmonitor.store import Store


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store=Store(Config(data_dir=Path(self.tmp.name)))
        self.previous=api._store
        api._store=self.store
        self.client=TestClient(api.app)
        self.now=time.time()

    def tearDown(self):
        self.client.close()
        api._store=self.previous
        self.tmp.cleanup()

    def event(self,uid='one',title='Oil tanker attacked and shipping disrupted near Suez canal',**kwargs):
        defaults=dict(ts=self.now-120,source='rss',category='headline',region='MIDDLE_EAST',
                      country='EG',url='https://example.org/'+uid,raw={'feed':'Synthetic publisher'})
        defaults.update(kwargs)
        return Event(uid=uid,title=title,severity=.3,**defaults)

    def add(self,*events):
        self.store.insert_events(events)
        return intel.stories(self.store)[0]['id']

    def healthy(self,source='rss',fetched=1):
        record_run(self.store,source,ok=True,fetched=fetched,latest_ts=self.now)

    def test_duplicate_correction_and_cutoff(self):
        sid=self.add(self.event())
        self.add(self.event())
        self.assertEqual(len(intel.evidence(self.store,sid)),1)
        cutoff=time.time()
        time.sleep(.002)
        self.add(self.event(title='Oil tanker attack denied; shipping is not disrupted'))
        rows=intel.evidence(self.store,sid)
        self.assertEqual(len(rows),2)
        self.assertIn('denied',rows[-1]['title'])
        self.assertEqual(len(intel.evidence(self.store,sid,cutoff)),1)
        self.assertEqual(intel.assess(self.store,sid),[])
        self.assertEqual(intel.evidence(self.store,sid,cutoff)[0]['title'],self.event().title)
        self.assertEqual(self.store.query('SELECT title FROM events WHERE uid=?',('one',))[0][0],self.event().title)

    def test_syndication_and_unrelated_country(self):
        self.add(self.event(),self.event('two',raw={'feed':'Another publisher'}))
        stories=intel.stories(self.store)
        self.assertEqual(len(stories),1)
        self.assertEqual(stories[0]['distinct_wordings'],1)
        self.assertEqual(stories[0]['publishers'],2)
        self.add(self.event('three',country='US'))
        self.assertEqual(len(intel.stories(self.store)),2)

    def test_reverted_headline_does_not_create_revision_every_poll(self):
        sid=self.add(self.event())
        self.add(self.event(title='Oil tanker attack denied; shipping is not disrupted'))
        self.add(self.event())
        self.add(self.event())
        self.assertEqual(len(intel.evidence(self.store,sid)),3)

    def test_correction_retracts_saved_impact_without_rewriting_it(self):
        sid=self.add(self.event())
        intel.publish(self.store)
        self.add(self.event(title='Oil tanker attack denied; shipping is not disrupted'))
        intel.publish(self.store)
        docs=[json.loads(r[0]) for r in self.store.query('SELECT document FROM intel_assessments ORDER BY rowid')]
        self.assertEqual([d['status'] for d in docs],['possible_impact','possible_impact','not_supported','not_supported'])

    def test_merge_split_undo_and_historical_membership(self):
        sid=self.add(self.event())
        other=self.add(self.event('other','Flood affects roads in England',country='GB',region='EUROPE'))
        cutoff=time.time()
        time.sleep(.002)
        merged=intel.edit_membership(self.store,operation='merge',story_id=other,target_id=sid)
        self.assertEqual(len(intel.evidence(self.store,sid)),2)
        self.assertEqual(len(intel.evidence(self.store,sid,cutoff)),1)
        intel.edit_membership(self.store,operation='undo',edit_id=merged['edit_id'])
        self.assertEqual(len(intel.evidence(self.store,sid)),1)
        self.add(self.event('two',raw={'feed':'Second publisher'}))
        rows=intel.evidence(self.store,sid)
        split=intel.edit_membership(self.store,operation='split',story_id=sid,evidence_ids=[rows[-1]['id']])
        self.assertEqual(len(intel.evidence(self.store,split['story_id'])),1)
        intel.edit_membership(self.store,operation='undo',edit_id=split['edit_id'])
        self.assertEqual(len(intel.evidence(self.store,sid)),2)

    def test_cross_outlet_reports_form_one_case(self):
        """Two outlets describing one event differently belong in one case."""
        sid=self.add(self.event('first','Amazon cargo plane crashes at Miami airport killing five',
                                raw={'feed':'first-outlet'}))
        self.add(self.event('second','At least five dead after Amazon cargo plane crashes at Miami airport',
                            raw={'feed':'second-outlet'}))
        self.assertEqual(len(intel.evidence(self.store,sid)),2)

    def test_unrelated_reports_of_one_category_stay_apart(self):
        sid=self.add(self.event('first',raw={'feed':'first-outlet'}))
        self.add(self.event('second','Parliament debates the new budget as the election result is disputed',
                            raw={'feed':'second-outlet'}))
        self.assertEqual(len(intel.evidence(self.store,sid)),1)
        self.assertEqual(len(intel.stories(self.store)),2)

    def test_templated_feed_needs_a_rare_anchor_to_group(self):
        """Boilerplate cannot carry a merge; a place name can.

        Every title here has the same shape, so containment alone would fuse
        unrelated earthquakes. Only the shared place name is rare enough to say
        two agencies described the same event.
        """
        template='Green earthquake (Magnitude 4.1M, Depth:10km) in %s'
        for n,place in enumerate(('Tolmachevo','Nikolayevsk','Yelizovo','Ossora')):
            self.add(self.event('agency-one-%d'%n,template%place,category='seismic',
                                raw={'feed':'agency-one'}))
        # A second agency, different wording, on a place already filed: the
        # place name is the anchor and these are one quake.
        self.add(self.event('agency-two-known',
                            'Earthquake of magnitude 4.1 recorded at depth near Tolmachevo',
                            category='seismic',raw={'feed':'agency-two'}))
        # Same wording, a place never filed: only boilerplate is shared.
        self.add(self.event('agency-two-new',
                            'Earthquake of magnitude 4.1 recorded at depth near Kholmsk',
                            category='seismic',raw={'feed':'agency-two'}))
        sizes=sorted(len(intel.evidence(self.store,s['id'])) for s in intel.stories(self.store))
        self.assertEqual(sizes,[1,1,1,1,2])

    def test_repeat_notifications_of_one_alert_stay_one_case(self):
        """An agency re-emitting an ongoing alert repeats itself word for word.

        It also does so under a fresh uid, so the dedupe path never catches it.
        Identical wording is one notification restated, and grouping it does not
        need a second publisher — otherwise every re-notification of one fire
        becomes its own case.
        """
        alert='Green forest fire notification in Mozambique'
        sid=self.add(self.event('alert-1',alert,category='wildfire',raw={'feed':'gdacs'}))
        for n in range(2,6):
            self.add(self.event('alert-%d'%n,alert,category='wildfire',raw={'feed':'gdacs'}))
        self.assertEqual(len(intel.evidence(self.store,sid)),5)
        self.assertEqual(len(intel.stories(self.store)),1)
        # A different fire from the same feed is a different alert, not this one.
        self.add(self.event('other-fire','Green forest fire notification in Angola',
                            category='wildfire',raw={'feed':'gdacs'}))
        self.assertEqual(len(intel.stories(self.store)),2)
        self.assertEqual(len(intel.evidence(self.store,sid)),5)

    def test_short_headline_does_not_bridge_unrelated_cases(self):
        """A six-token headline scores high containment against anything.

        Containment divides by the shorter title, so these two share four words
        and score .67 — yet the overlap is a fifth of everything said. Both real
        titles; left to containment alone they fused the 9/11 anniversary and an
        unrelated CIA release into one case.
        """
        hub=self.add(self.event('hub','Al-Qaida: 25 years after 9/11',raw={'feed':'first-outlet'}))
        self.add(self.event('other',"49 days before 9/11 a businessman took the Twin Towers"
                                    " lease and 25 years later rebuilding nears its end",
                            raw={'feed':'second-outlet'}))
        self.assertEqual(len(intel.evidence(self.store,hub)),1)
        # The same floor must not cost a genuine pair: these two agree on most
        # of what either says, so they belong together.
        pair=self.add(self.event('cia-one','CIA releases dozens of presidential daily briefs'
                                           ' on Bin Laden and al-Qaida from before 9/11',
                                 raw={'feed':'third-outlet'}))
        self.add(self.event('cia-two','CIA releases dozens of presidential daily briefs'
                                      ' on Laden and al-Qaeda',raw={'feed':'fourth-outlet'}))
        self.assertEqual(len(intel.evidence(self.store,pair)),2)

    def test_regroup_merges_history_the_gate_missed(self):
        """A retuned gate reaches evidence already indexed only through regroup."""
        with patch.object(intel,'MIN_CONTAINMENT',1.01):   # as if under a stricter rule
            sid=self.add(self.event('first','Amazon cargo plane crashes at Miami airport killing five',
                                    raw={'feed':'first-outlet'}))
            self.add(self.event('second','At least five dead after Amazon cargo plane crashes at Miami airport',
                                raw={'feed':'second-outlet'}))
        self.assertEqual(len(intel.evidence(self.store,sid)),1)
        report=intel.regroup(self.store)
        self.assertEqual(report['moved'],1)
        self.assertEqual(report['stories_emptied'],1)
        self.assertEqual(len(intel.evidence(self.store,sid)),2)
        # Idempotent: a second pass has nothing left to move.
        self.assertEqual(intel.regroup(self.store)['moved'],0)

    def test_regroup_leaves_assessed_cases_alone(self):
        """Moving evidence would change what a published assessment covers."""
        with patch.object(intel,'MIN_CONTAINMENT',1.01):
            sid=self.add(self.event('first',raw={'feed':'first-outlet'}))
            self.add(self.event('second','Shipping disrupted after an oil tanker was attacked in the Suez canal',
                                raw={'feed':'second-outlet'}))
        self.healthy()
        intel.publish(self.store)
        self.assertTrue(self.store.query('SELECT count(*) FROM intel_assessments')[0][0])
        report=intel.regroup(self.store)
        self.assertEqual(report['moved'],0)
        self.assertEqual(report['skipped_by_assessment'],2)
        self.assertEqual(len(intel.evidence(self.store,sid)),1)

    def test_impact_is_qualified_and_location_scoped(self):
        sid=self.add(self.event())
        results=intel.assess(self.store,sid)
        self.assertEqual({r['rule'] for r in results},{'fuel_transport','food_goods'})
        self.assertTrue(all(r['status']=='possible_impact' for r in results))
        self.assertEqual(intel.assess(self.store,sid,'IN'),[])
        self.assertEqual(intel.briefing(self.store,'IN')['cards'],[])

    def test_assessments_idempotent_and_preserved(self):
        sid=self.add(self.event())
        intel.publish(self.store)
        intel.publish(self.store)
        count=self.store.query('SELECT COUNT(*) FROM intel_assessments')[0][0]
        self.assertEqual(count,2)
        cutoff=time.time()
        time.sleep(.002)
        self.add(self.event('more','Oil refinery damaged and fuel shipping halted'))
        intel.publish(self.store)
        result=self.client.get(f'/api/intel/v1/stories/{sid}',params={'at':cutoff}).json()
        self.assertTrue(all(a['created']<=cutoff for a in result['assessment_history']))

    def test_archive_retention_permissions(self):
        sid=self.add(self.event())
        physical=self.add(self.event('quake','Synthetic earthquake report',source='usgs',category='seismic'))
        with self.store._conn() as c:
            c.execute('DELETE FROM events')
        self.assertIn('unavailable',intel.evidence(self.store,sid)[0]['title'])
        self.assertEqual(intel.evidence(self.store,physical)[0]['title'],'Synthetic earthquake report')
        self.assertEqual(intel.evidence(self.store,sid)[0]['url'],'https://example.org/one')

    def test_watch_dedup_and_stale_suspension(self):
        sid=self.add(self.event())
        for source in ('rss','uk_fuel','uk_ons'):
            self.healthy(source)
        intel.save_watch(self.store,sid)
        self.assertEqual(len(intel.watches(self.store)['updates']),1)
        intel.evaluate_watches(self.store)
        self.add(self.event('copy',raw={'feed':'Syndicated copy'}))
        intel.evaluate_watches(self.store)
        self.assertEqual(len(intel.watches(self.store)['updates']),1)
        record_run(self.store,'rss',ok=False,fetched=0,error='timeout')
        intel.evaluate_watches(self.store)
        intel.evaluate_watches(self.store)
        self.assertEqual(len(intel.watches(self.store)['updates']),2)
        self.assertEqual(intel.watches(self.store)['items'][0]['last_state'],'suspended')
        self.healthy()
        intel.evaluate_watches(self.store)
        self.assertEqual(len(intel.watches(self.store)['updates']),3)

    def test_revised_observations_are_as_of(self):
        self.store.register_series([Series('uk.fuel.petrol','uk_fuel','financial','pence_per_litre')])
        self.store.insert_observations([Observation('uk.fuel.petrol',self.now-3600,140)])
        cutoff=time.time()
        time.sleep(.002)
        self.store.insert_observations([Observation('uk.fuel.petrol',self.now-3600,145)])
        self.assertEqual(intel.indicators(self.store,cutoff)[0]['value'],140)
        self.assertEqual(intel.indicators(self.store)[0]['value'],145)

    def test_source_empty_error_and_old_release(self):
        self.healthy('uk_flood',fetched=0)
        self.assertEqual(next(s for s in coverage(self.store) if s['id']=='uk_flood')['status'],'empty')
        record_run(self.store,'uk_flood',ok=False,fetched=0,error='timeout')
        self.assertEqual(next(s for s in coverage(self.store) if s['id']=='uk_flood')['status'],'error')
        record_run(self.store,'uk_fuel',ok=True,fetched=12,latest_ts=self.now-30*86400)
        self.assertEqual(next(s for s in coverage(self.store) if s['id']=='uk_fuel')['status'],'stale')

    def test_patterns_refuse_thin_collection(self):
        self.add(self.event())
        self.healthy()
        report=patterns(self.store)
        self.assertEqual(report['status'],'insufficient_history')
        self.assertEqual(report['anomalies'],[])
        self.assertEqual(report['associations'],[])

    def test_flood_disappearance_and_withdrawal_are_not_all_clear(self):
        event=self.event(source='uk_flood',category='flood',country='GB',region='EUROPE',
                         title='Flood warning: Test river',raw={'severityLevel':2,'county':'Oxfordshire'})
        sid=self.add(event)
        record_run(self.store,'uk_flood',ok=True,fetched=1,present_uids=['one'])
        self.assertEqual(intel.assess(self.store,sid)[0]['status'],'possible_impact')
        self.assertEqual(intel.briefing(self.store,county='Kent')['cards'],[])
        record_run(self.store,'uk_flood',ok=True,fetched=0,present_uids=[])
        self.assertEqual(intel.assess(self.store,sid)[0]['status'],'not_in_latest_feed')
        self.add(self.event(source='uk_flood',category='flood',country='GB',region='EUROPE',
                            title='Warning no longer in force: Test river',raw={'severityLevel':4,'county':'Oxfordshire'}))
        record_run(self.store,'uk_flood',ok=True,fetched=1,present_uids=['one'])
        self.assertEqual(intel.assess(self.store,sid)[0]['status'],'withdrawn')

    def test_watch_retains_indicator_outcome_and_suspends_on_missing_dependency(self):
        sid=self.add(self.event())
        self.healthy('rss')
        self.healthy('uk_ons')
        intel.save_watch(self.store,sid)
        self.assertEqual(intel.watches(self.store)['items'][0]['last_state'],'suspended')
        self.healthy('uk_fuel')
        self.store.register_series([Series('uk.fuel.petrol','uk_fuel','financial','pence_per_litre')])
        self.store.insert_observations([Observation('uk.fuel.petrol',self.now-3600,140)])
        intel.evaluate_watches(self.store)
        self.store.insert_observations([Observation('uk.fuel.petrol',self.now-1200,145)])
        intel.evaluate_watches(self.store)
        latest=intel.watches(self.store)['updates'][0]
        self.assertEqual(latest['document']['indicators']['uk.fuel.petrol']['value'],145)
        self.assertIn('not proof',latest['document']['outcome'])

    def test_patterns_have_no_false_spike_when_corpus_expands_uniformly(self):
        end=int(self.now//3600)*3600
        start=end-8*86400
        with self.store._conn() as c:
            for h in range(192):
                stamp=start+h*3600
                for minute in (0,15,30,45):
                    c.execute('INSERT INTO collection_runs(source,attempted,ok,fetched,new_rows) VALUES(?,?,?,?,?)',
                              ('rss',stamp+minute*60,1,10,10))
                multiplier=4 if h>=168 else 1
                for cat in ('conflict','headline'):
                    for index in range(multiplier):
                        uid=f'{h}-{cat}-{index}'
                        c.execute('INSERT INTO intel_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                  (uid,uid,stamp,stamp,'rss',cat,'EUROPE','GB','',None,'Test publisher',uid,'{}'))
        self.healthy()
        report=patterns(self.store)
        self.assertEqual(report['status'],'ready')
        self.assertEqual(report['anomalies'],[])

    def test_prune_keeps_assessments_and_removes_restricted_text(self):
        sid=self.add(self.event(ts=self.now-2*86400))
        intel.publish(self.store)
        self.store.prune(days=1)
        self.assertEqual(self.store.query('SELECT COUNT(*) FROM intel_retained_text')[0][0],0)
        self.assertTrue(self.store.query('SELECT 1 FROM intel_assessments WHERE story_id=?',(sid,)))
        self.assertIn('unavailable',intel.evidence(self.store,sid)[0]['title'])

    def test_bootstrap_is_resumable_and_does_not_backdate_knowledge(self):
        event=self.event()
        # Simulate an event collected before the intelligence tables existed.
        with self.store._conn() as c:
            c.execute('INSERT INTO events(uid,ts,source,category,title,severity,lat,lon,region,country,url,raw,ingested) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      event.as_row()+(self.now-60,))
        before=time.time()
        time.sleep(.002)
        self.assertEqual(intel.bootstrap(self.store),1)
        self.assertEqual(intel.bootstrap(self.store),0)
        self.assertEqual(intel.stories(self.store,before),[])

    def test_api_validation_and_cross_origin(self):
        for path in ('briefing?location=invalid','stories?limit=0','stories?offset=-1'):
            self.assertEqual(self.client.get('/api/intel/v1/'+path).status_code,422)
        for path in ('briefing','stories','sources','patterns'):
            self.assertEqual(self.client.get('/api/intel/v1/'+path,params={'at':'nan'}).status_code,400)
        self.assertEqual(self.client.post('/api/intel/v1/refresh',json={},headers={'Origin':'https://example.org'}).status_code,403)
        sid=self.add(self.event())
        self.assertEqual(self.client.post('/api/intel/v1/watches',json={'story_id':sid}).status_code,200)
        for path in ('/','/research','/preview/','/intelligence/style.css','/intelligence/app.js'):
            self.assertEqual(self.client.get(path).status_code,200)


class UKParserTests(unittest.TestCase):
    def test_fuel_units_and_dates(self):
        batch=parse_fuel('Date,ULSP pump price,ULSD pump price\n07/09/2026,140.5,148.1\n')
        self.assertEqual(len(batch.observations),2)
        self.assertEqual(batch.observations[0].value,140.5)
        with self.assertRaises(ValueError):
            parse_fuel('Date,ULSP,ULSD\n07/09/2026,1.4,1.5\n')

    def test_ons_schema_and_nonfinite(self):
        data={'description':{'cdid':'D7BT','title':'CPI INDEX 00 ALL ITEMS 2015=100'},'months':[{'date':'2026 JUL','value':'140.1'}]}
        self.assertEqual(len(parse_ons(data).observations),1)
        data['months'][0]['value']='NaN'
        with self.assertRaises(ValueError):parse_ons(data)

    def test_flood_empty_and_withdrawn(self):
        self.assertEqual(parse_floods({'items':[]}).events,[])
        with self.assertRaises(ValueError):parse_floods({'error':'not available'})
        data={'items':[{'severityLevel':4,'severity':'Warning no longer in force','floodAreaID':'TEST',
                       'timeMessageChanged':'2026-09-10T12:00:00Z','description':'Test river',
                       'floodArea':{'county':'Oxfordshire'}}]}
        event=parse_floods(data).events[0]
        self.assertEqual(event.country,'GB')
        self.assertEqual(event.raw['status'],'withdrawn')
        self.assertEqual(event.severity,0)


if __name__=='__main__':
    unittest.main()
