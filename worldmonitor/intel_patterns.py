"""Exploratory patterns with explicit denominators and collection continuity gates."""
from __future__ import annotations

import json
import math
import statistics
import time
from collections import defaultdict
from itertools import combinations

from .intelligence import evidence, stories, _latest
from .research import _pearson
from .source_registry import coverage


def patterns(store, at=None):
    end=int((time.time() if at is None else at)//3600)*3600
    start=end-8*86400
    health=coverage(store,at)
    eligible=[]
    gates=[]
    for source in health:
        cadence=source['cadence_s']
        if cadence>3600 or source['id'] in ('iss','markets','polymarket','gdelt'):
            continue
        runs=store.query('SELECT attempted,ok FROM collection_runs WHERE source=? AND attempted BETWEEN ? AND ? ORDER BY attempted',
                         (source['id'],start,end))
        successful=[t for t,ok in runs if ok]
        gaps=[b-a for a,b in zip([start]+successful,successful+[end])]
        # A successful poll cannot represent the many missing hours before it.
        complete=bool(successful) and max(gaps)<=3*cadence and source['status'] in ('fresh','empty')
        gates.append(dict(source=source['id'],status='ready' if complete else 'insufficient_continuity',
                          successful_polls=len(successful),largest_gap_hours=round(max(gaps)/3600,2)))
        if complete:
            eligible.append(source['id'])
    anomalies=[]
    associations=[]
    if eligible:
        marks=','.join('?' for _ in eligible)
        rows=store.query(f'''SELECT source || ':' || publisher,region,category,CAST(ts/3600 AS INTEGER)*3600,
            COUNT(DISTINCT fingerprint) FROM intel_evidence
            WHERE source IN ({marks}) AND ts>=? AND ts<? AND ingested<=?
            GROUP BY 1,2,3,4''',(*eligible,start,end,time.time() if at is None else at))
        counts=defaultdict(lambda:defaultdict(int))
        totals=defaultdict(lambda:defaultdict(int))
        for source,region,category,hour,count in rows:
            counts[(source,region,category)][hour]+=count
            totals[source][hour]+=count
        series=[]
        for key,values in counts.items():
            source,region,category=key
            daily=[]
            for day in range(8):
                hours=range(start+day*86400,start+(day+1)*86400,3600)
                numerator=sum(values[h] for h in hours)
                denominator=sum(totals[source][h] for h in hours)
                daily.append((numerator,denominator))
            if all(total>=10 for _,total in daily) and sum(n for n,_ in daily[:-1])>=20:
                baseline=[n/d for n,d in daily[:-1]]
                current=daily[-1][0]/daily[-1][1]
                sd=statistics.stdev(baseline)
                z=(current-statistics.mean(baseline))/sd if sd>0 else None
                if z is not None and abs(z)>=2 and daily[-1][0]>=8:
                    anomalies.append(dict(source=source,region=region,category=category,z=round(z,2),
                         current_share=current,baseline_share=statistics.mean(baseline),
                         recent_reports=daily[-1][0],baseline_reports=sum(n for n,_ in daily[:-1]),
                         status='exploratory',denominator='All distinct headline wordings from the same publisher and collector in each day',
                         caveat='A reporting-share anomaly, not a measured change in real-world danger.'))
            hourly=[values[h]/totals[source][h] if totals[source][h] else 0 for h in range(start,end,3600)]
            if sum(v>0 for v in hourly)>=24:
                series.append((key,hourly,sum(values.values())))
        series=sorted(series,key=lambda row:-row[2])[:6]
        for a,b in combinations(series,2):
            # Different independent measurement bases can be inspected, but no
            # same-source compositional complement is sold as a relationship.
            if a[0][0]==b[0][0]:
                continue
            curve=[]
            for lag in range(-12,13):
                x=a[1][:len(a[1])-lag] if lag>=0 else a[1][-lag:]
                y=b[1][lag:] if lag>=0 else b[1][:len(b[1])+lag]
                r=_pearson(x,y)
                if r is not None:
                    curve.append(dict(lag_hours=lag,r=round(r,3),samples=len(x)))
            if curve:
                best=max(curve,key=lambda p:abs(p['r']))
                if abs(best['r'])>=.6:
                    associations.append(dict(a=list(a[0]),b=list(b[0]),best=best,status='exploratory',
                        caveat='Selected from multiple lags and pairs; not significance-tested, causal or predictive. Shared drivers and reporting delays may explain it.'))
    recurring=[]
    for story in stories(store,at,limit=100):
        rows=_latest(evidence(store,story['id'],at))
        days={int(r['ts']//86400) for r in rows if start<=r['ts']<end}
        wordings={r['fingerprint'] for r in rows if start<=r['ts']<end}
        if len(days)>=3 and len(wordings)>=3:
            recurring.append(dict(story_id=story['id'],title=story['title'],days=len(days),
                                  distinct_wordings=len(wordings),status='observed_reporting_recurrence',
                                  caveat='Repeated reporting within one story; not proof the physical event repeated.'))
    return dict(api_version=1,known_at=at,window_start=start,window_end=end,
                status='ready' if eligible else 'insufficient_history',required_history_days=8,
                continuity=gates,anomalies=anomalies,associations=associations,recurring=recurring,
                evidence_endpoint='/api/intel/v1/stories',
                prediction_status='No predictive skill is claimed; prospective outcomes are retained in watch updates.')
