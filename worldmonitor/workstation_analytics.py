"""Qualified complete-bucket analytics. Missing collection is never zero."""
from collections import defaultdict
import statistics
import time


def standardized(value,baseline,min_samples=7):
    if value is None or len(baseline)<min_samples or any(x is None for x in baseline):
        return None
    sd=statistics.stdev(baseline)
    return (value-statistics.mean(baseline))/sd if sd>0 else None


def watch_series(store,query,at=None):
    """Daily shares within each collector; no cross-substrate denominator."""
    import re
    known=time.time() if at is None else at
    end=int(known//86400)*86400;start=end-8*86400
    filters=['e.ingested<=?','e.ts>=?','e.ts<?','m.since<=?','(m.until IS NULL OR m.until>?)']
    args=[known,start,end,known,known]
    join='';words=re.findall(r'\w+',query.get('q',''))
    if words:
        join='JOIN ws_fts f ON f.evidence_id=e.id';filters.append('ws_fts MATCH ?');args.append(' AND '.join('"'+w+'"' for w in words))
    elif query.get('q'):
        return []
    for key in ('source','category','country','region'):
        if query.get(key):filters.append('e.'+key+'=?');args.append(query[key])
    matches=store.query(f'''SELECT e.source,CAST(e.ts/86400 AS INTEGER)*86400,COUNT(DISTINCT e.uid)
       FROM intel_evidence e JOIN intel_membership m ON m.evidence_id=e.id {join}
       WHERE {' AND '.join(filters)} GROUP BY 1,2''',tuple(args))
    totals=store.query('''SELECT source,CAST(ts/86400 AS INTEGER)*86400,COUNT(DISTINCT uid)
       FROM intel_evidence WHERE ingested<=? AND ts>=? AND ts<? GROUP BY 1,2''',(known,start,end))
    numerators={(source,int(day)):count for source,day,count in matches}
    denominators={(source,int(day)):count for source,day,count in totals}
    sources={s for s,_ in denominators}
    if query.get('source'):sources={query['source']}
    result=[]
    for source in sorted(sources):
        cadence=store.cfg.collector_intervals_s.get(source)
        # Statistics-release cadence does not imply complete event coverage.
        if not cadence or cadence>3600: continue
        buckets=[]
        for day in range(start,end,86400):
            runs=store.query('SELECT attempted,ok,error FROM collection_runs WHERE source=? AND attempted>=? AND attempted<? AND attempted<=? ORDER BY attempted',(source,day,day+86400,known))
            successes=[t for t,ok,error in runs if ok and not error]
            gaps=[b-a for a,b in zip([day]+successes,successes+[day+86400])]
            complete=bool(successes) and max(gaps)<=3*cadence
            denominator=denominators.get((source,day),0);numerator=numerators.get((source,day),0)
            buckets.append(dict(start=day,count=numerator if complete else None,denominator=denominator if complete else None,
                share=numerator/denominator if complete and denominator else None,status='ready' if complete and denominator>=20 else 'weak' if complete else 'unknown'))
        baseline=[b['share'] for b in buckets[:-1]];current=buckets[-1]
        ready=all(b['status']=='ready' for b in buckets)
        z=standardized(current['share'],baseline) if ready else None
        change=current['share']-statistics.mean(baseline) if ready else None
        result.append(dict(source=source,buckets=buckets,normalized_change=change,deviation=z,status='ready' if ready and z is not None else 'weak',
            denominator='Distinct retained event UIDs from this same collector in each complete day; query geography/category constrain numerator only'))
    return result


def analyze(store,kind,at=None,region=''):
    if kind not in {'dyads','amplification','divergence'}: raise ValueError('Unknown analytics kind')
    known=time.time() if at is None else at
    end=int(known//3600)*3600; start=end-8*86400
    slice_rows=store.query("SELECT DISTINCT slice_ts FROM fetched_slices WHERE key LIKE 'gdelt:%' AND slice_ts>=? AND slice_ts<? AND fetched<=?",(start,end,known))
    slices={int(r[0]) for r in slice_rows if r[0] is not None}
    complete={h for h in range(start,end,3600) if all(h+i*900 in slices for i in range(4))}
    base=dict(version=1,kind=kind,known_at=known,start=start,end=end,complete_hours=len(complete),expected_hours=192,
              status='insufficient_history',items=[],qualification='Missing collection is unknown, not zero. Counts describe this installation and source corpus only.')
    region_clause=' AND region=?' if region else ''; args=(start,end,known)+((region,) if region else ())
    if kind=='dyads':
        counts=store.query('''SELECT actor1_code,actor2_code,MAX(actor1),MAX(actor2),COUNT(*) FROM events
            WHERE source='gdelt' AND ts>=? AND ts<? AND ingested<=?'''+region_clause+''' AND actor1_code IS NOT NULL AND actor2_code IS NOT NULL
            GROUP BY actor1_code,actor2_code ORDER BY COUNT(*) DESC LIMIT 100''',args)
        total=store.query("SELECT count(*),sum(actor1_code IS NOT NULL AND actor2_code IS NOT NULL) FROM events WHERE source='gdelt' AND ts>=? AND ts<? AND ingested<=?"+region_clause,args)[0]
        # An empty window on a young corpus is not a corpus that cannot be coded.
        # Actor codes are populated going forward only, so rows collected before
        # that carry none and no backfill exists; reporting both cases as
        # 'unavailable' makes a panel that is merely young read as broken.
        coded_ever=store.query("SELECT count(*) FROM events WHERE source='gdelt' AND actor1_code IS NOT NULL AND actor2_code IS NOT NULL")[0][0]
        base.update(status='observed_subset' if counts else 'awaiting_coded_events' if coded_ever else 'unavailable_actor_codes',
            actor_code_coverage=dict(total=total[0],coded=total[1] or 0,coded_all_time=coded_ever),
            items=[dict(actor1_code=a,actor2_code=b,actor1_name=n1,actor2_name=n2,events=n,direction='actor1 to actor2',weak=n<10) for a,b,n1,n2,n in counts],
            coverage_note=None if counts else ('Actor coding is live but no coded event falls in this window yet.' if coded_ever
                else 'No collected event carries actor codes; coding applies to newly collected events only.'),
            qualification='Directed coded actor pairs, with stored names retained. Historical names are not actor codes. Incomplete collection cannot establish a rate change.')
        return base
    if kind=='amplification':
        raw=store.query('''SELECT CAST(ts/3600 AS INTEGER)*3600,mentions,num_sources FROM events
          WHERE source='gdelt' AND ts>=? AND ts<? AND ingested<=?'''+region_clause+' AND mentions>=num_sources AND num_sources>0',args)
        buckets=defaultdict(list)
        for hour,mentions,sources in raw:
            if hour in complete: buckets[hour].append((mentions,sources))
        # Ratio of sums within the exact eligible corpus, not publisher independence.
        daily=[]
        for day in range(8):
            hours=list(range(start+day*86400,start+(day+1)*86400,3600))
            pairs=[p for h in hours for p in buckets[h]]
            valid=all(h in complete for h in hours)
            mentions=sum(p[0] for p in pairs); sources=sum(p[1] for p in pairs)
            daily.append(dict(start=hours[0],ratio=mentions/sources if valid and sources else None,mentions=mentions if valid else None,sources=sources if valid else None,weak=not valid or len(pairs)<20))
        current=daily[-1]; baseline=[d['ratio'] for d in daily[:-1]]
        z=standardized(current['ratio'],baseline) if not any(d['weak'] for d in daily) else None
        base.update(status='weak' if current['weak'] else 'measured_ratio',items=daily,deviation=z,
                    qualification='Coverage repetition: sum of valid GDELT mentions / sum of matching GDELT source counts. This is not independent corroboration or evidence of manipulation.')
        return base
    # Source-specific hazards versus region share in one stable media substrate.
    comparisons=[]
    for source in ('usgs','gdacs','eonet'):
        cadence=store.cfg.collector_intervals_s.get(source,900)
        runs=store.query('SELECT attempted,ok,error FROM collection_runs WHERE source=? AND attempted>=? AND attempted<?',(source,start,end))
        successful=sorted(t for t,ok,error in runs if ok and not error)
        gaps=[b-a for a,b in zip([start]+successful,successful+[end])]
        if not successful or max(gaps)>3*cadence or len(complete)<192:
            comparisons.append(dict(source=source,status='insufficient_collection',hazard_z=None,media_z=None,divergence=None));continue
        hazard=[];attention=[]
        for day in range(8):
            a=start+day*86400;b=a+86400
            hazard.append(store.query('SELECT count(*) FROM events WHERE source=? AND ts>=? AND ts<? AND ingested<=?'+region_clause,(source,a,b,known)+((region,) if region else ()))[0][0])
            total=store.query("SELECT count(*) FROM events WHERE source='gdelt' AND ts>=? AND ts<? AND ingested<=?",(a,b,known))[0][0]
            local=store.query("SELECT count(*) FROM events WHERE source='gdelt' AND ts>=? AND ts<? AND ingested<=?"+region_clause,(a,b,known)+((region,) if region else ()))[0][0]
            attention.append(local/total if total>=20 else None)
        hz=standardized(hazard[-1],hazard[:-1]); mz=standardized(attention[-1],attention[:-1])
        comparisons.append(dict(source=source,status='exploratory' if hz is not None and mz is not None else 'weak',hazard_z=hz,media_z=mz,divergence=hz-mz if hz is not None and mz is not None else None))
    base.update(items=comparisons,status='exploratory' if any(x['divergence'] is not None for x in comparisons) else 'insufficient_history',
                qualification='Source-specific hazard event counts versus normalized regional GDELT attention. Unmatched regional divergence does not prove an individual disaster was neglected.')
    return base
