"""Representative synthetic metadata benchmark; never writes to the live store.

Run: python tests/benchmark_workstation.py --rows 1000000 --out build/benchmark.json
"""
import argparse
import json
from pathlib import Path
import platform
import tempfile
import time
from worldmonitor.config import Config
from worldmonitor.store import Store
from worldmonitor import workstation as ws


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--rows',type=int,default=1000000);parser.add_argument('--out',default='build/benchmark.json');args=parser.parse_args()
    if not 100<=args.rows<=1000000: raise ValueError('Use 100 to 1,000,000 rows')
    with tempfile.TemporaryDirectory() as tmp:
        store=Store(Config(data_dir=Path(tmp)))
        now=time.time();started=time.perf_counter()
        with store._conn() as c:
            for start in range(0,args.rows,10000):
                end=min(start+10000,args.rows)
                case_ids=range(start//50,(end-1)//50+1)
                c.executemany('INSERT OR IGNORE INTO intel_stories VALUES(?,?,?,?,?,?)',[(f'case-{i}',now-1,'hazard','EUROPE','GB','Fixture case') for i in case_ids])
                c.executemany('INSERT INTO intel_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',[(f'e-{i}',f'u-{i}',now-1,now-1000,'usgs','hazard','EUROPE','GB',f'Fixture bridge update zone{i%1000} record{i}',f'https://example.org/{i}','Synthetic agency',f'fp-{i}','{}') for i in range(start,end)])
                c.executemany('INSERT INTO intel_membership VALUES(?,?,?,NULL)',[(f'e-{i}',f'case-{i//50}',now-1) for i in range(start,end)])
                if start%100000==0: print(f'Generated {end:,} records',flush=True)
        report=dict(rows=args.rows,platform=platform.platform(),processor=platform.processor(),python=platform.python_version(),load_seconds=round(time.perf_counter()-started,2),measurements={})
        for name,fn in [('case_open',lambda:ws.case_file(store,'case-100')),('ordinary_search',lambda:ws.search(store,{'q':'zone125'})),('common_term_search',lambda:ws.search(store,{'q':'bridge'})),('graph',lambda:ws.graph(store,'case-100',limit=500))]:
            elapsed=[]
            for _ in range(5):
                t=time.perf_counter();fn();elapsed.append(round((time.perf_counter()-t)*1000,3))
            report['measurements'][name]=dict(milliseconds=elapsed,warm_max_ms=max(elapsed[1:]))
        report['targets_met']=report['measurements']['case_open']['warm_max_ms']<1000 and report['measurements']['ordinary_search']['warm_max_ms']<2000
        report['limitation']='Backend timings only; browser interaction latency must be measured separately. Synthetic title and membership distributions are not a retrieval-quality evaluation.'
        Path(args.out).parent.mkdir(exist_ok=True,parents=True);Path(args.out).write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report,indent=2))


if __name__=='__main__': main()
