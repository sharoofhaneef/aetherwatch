"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import sys
import time

from . import CALLSIGN, __version__
from .config import CONFIG
from .store import Store


def _cmd_once(args) -> int:
    from .daemon import Daemon
    d = Daemon(CONFIG)
    d.sweep(force=True)
    from .snapshot import write
    path = write(d.store, CONFIG)
    print(f"snapshot -> {path}")
    return 0


def _cmd_run(args) -> int:
    from .daemon import Daemon
    Daemon(CONFIG).run(cycles=args.cycles)
    return 0


def _cmd_backfill(args) -> int:
    from .backfill import run
    run(hours=args.hours, cfg=CONFIG)
    from .snapshot import write
    write(Store(CONFIG), CONFIG)
    return 0


def _cmd_dash(args) -> int:
    from .tui import run_dashboard
    if args.standalone:
        import threading
        from .daemon import Daemon

        def _pump() -> None:
            Daemon(CONFIG, log=lambda _m: None).run()

        threading.Thread(target=_pump, daemon=True).start()
    try:
        run_dashboard(CONFIG, skip_boot=args.no_boot, duration_s=args.duration)
    except KeyboardInterrupt:
        pass
    return 0


def _print_json(doc) -> int:
    json.dump(doc, sys.stdout, indent=2, default=str)
    print()
    return 0


def _cmd_search(args) -> int:
    from .research import search
    r = search(Store(CONFIG), args.query or "", days=args.days,
               sources=args.source, regions=args.region,
               categories=args.category, entity=args.entity, limit=args.limit)
    if args.json:
        return _print_json(r)
    print(f"{r['returned']} hits · by source {r['by_source']}")
    if r["by_outlet_country"]:
        print(f"publishers: {r['by_outlet_country']}")
    for h in r["hits"]:
        label = h["outlet"] or h["source"]
        print(f"  {h['iso']}  {label:<16} {h['region']:<12} sev {h['severity']:.2f}"
              f"  {h['title'][:88]}")
        if h["url"] and args.urls:
            print(f"      {h['url']}")
    print(f"\n{r['caveat']}")
    return 0


def _cmd_entity(args) -> int:
    from .research import entity_profile
    p = entity_profile(Store(CONFIG), args.entity, days=args.days)
    if args.json:
        return _print_json(p)
    if p.get("status") == "no_events":
        print(f"{p['entity']}: no events in {args.days}d")
        return 0
    print(f"{p['entity']} — {p['events']} mentions over {args.days}d")
    print(f"  sources           {p['sources']}")
    print(f"  publisher origins {p['outlet_countries'] or 'structured feeds only'}")
    if p["tone"]["mean"] is not None:
        print(f"  coverage tone     {p['tone']['mean']} (n={p['tone']['samples']})")
    print(f"  co-occurring      "
          + ", ".join(f"{c['entity']}({c['events']})" for c in p["co_occurring"][:8]))
    print("  top items:")
    for h in p["top_events"][:6]:
        print(f"    {h['iso']}  {(h['outlet'] or h['source']):<16} {h['title'][:82]}")
    print(f"\n{p['caveat']}")
    return 0


def _cmd_compare(args) -> int:
    from .research import compare
    r = compare(Store(CONFIG), args.a, args.b, days=args.days)
    if args.json:
        return _print_json(r)
    for side in ("a", "b"):
        p = r[side]
        if p.get("status") == "no_events":
            print(f"{p['entity']:<18} no events")
            continue
        tone = p["tone"]["mean"]
        print(f"{p['entity']:<18} {p['events']:>6} mentions | tone "
              f"{tone if tone is not None else 'n/a'} | publishers "
              f"{len(p['outlet_countries'])} | top co-mention "
              f"{p['co_occurring'][0]['entity'] if p['co_occurring'] else '-'}")
    print(f"\njoint items: {r['joint_count']}")
    for h in r["joint_events"][:8]:
        print(f"  {h['iso']}  {(h['outlet'] or h['source']):<16} {h['title'][:84]}")
    print(f"\n{r['caveat']}")
    return 0


def _cmd_framing(args) -> int:
    from .research import framing
    r = framing(Store(CONFIG), args.entity, days=args.days, axis=args.axis)
    if args.json:
        return _print_json(r)
    if r.get("status") == "insufficient_coverage":
        print(f"insufficient coverage: {r['groups']} "
              f"(need {r['needed_docs_per_group']} per group)")
        return 0
    print(f"{r['entity']} — distinctive vocabulary by {r['axis']}")
    for group, d in r["groups"].items():
        terms = ", ".join(t["term"] for t in d["distinctive_terms"][:10])
        print(f"  {group:<12} ({d['documents']:>3} headlines) {terms}")
    print(f"\n{r['caveat']}")
    return 0


def _cmd_spikes(args) -> int:
    from .research import spikes
    r = spikes(Store(CONFIG), hours=args.hours, baseline_days=args.baseline,
               kind=args.kind)
    if args.json:
        return _print_json(r)
    print(f"entities above {r['threshold']}x their {args.baseline}d baseline "
          f"(last {args.hours}h; corpus-wide change {r['corpus_ratio']}x, divided out):")
    for s in r["spikes"]:
        ratio = "NEW" if s["new_entity"] else f"{s['excess_ratio']}x"
        print(f"  {s['entity']:<22} {s['recent_mentions']:>5} mentions "
              f"{s['recent_per_hour']:>7.2f}/h vs {s['baseline_per_hour']:>6.3f}/h  {ratio}")
    print(f"\n{r['caveat']}")
    return 0


def _kv(spec: str) -> dict:
    out = {}
    for part in spec.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _cmd_leadlag(args) -> int:
    from .research import lead_lag
    r = lead_lag(Store(CONFIG), _kv(args.a), _kv(args.b), days=args.days,
                 bucket_hours=args.bucket, max_lag=args.max_lag)
    if args.json:
        return _print_json(r)
    if r["status"] != "ok":
        print(f"{r['status']}: {r['caveat']} (a={r['samples_a']} b={r['samples_b']} "
              f"need {r['needed']})")
        return 0
    print(f"A={r['a']}  B={r['b']}  bucket {r['bucket_hours']}h")
    print(f"  best: lag {r['best']['lag_hours']}h  r={r['best']['r']}  n={r['best']['n']}")
    print(f"  zero-lag r={r['at_zero_lag']['r']}")
    print(f"  {r['interpretation']}")
    print(f"\n{r['caveat']}")
    return 0


def _cmd_brief(args) -> int:
    from .brief import entity_brief, situation_brief
    store = Store(CONFIG)
    text = (entity_brief(store, args.entity, days=args.days) if args.entity
            else situation_brief(store, days=args.days, cfg=CONFIG))
    if args.out:
        from pathlib import Path
        Path(args.out).expanduser().write_text(text)
        print(f"brief -> {args.out}")
    else:
        print(text)
    return 0


def _cmd_serve(args) -> int:
    from .api import serve
    print(f"research console -> http://{args.host}:{args.port}/  (ctrl-c to stop)")
    serve(host=args.host, port=args.port)
    return 0


def _cmd_index(args) -> int:
    store = Store(CONFIG)
    if args.reconcile:
        store.reconcile_index(log=print)
        return 0
    n = store.index_backlog(log=print)
    print(f"indexed {n} events for search")
    return 0


def _cmd_web(args) -> int:
    from .web import bake
    path = bake(Store(CONFIG), CONFIG)
    print(f"dashboard -> {path}")
    if args.open:
        import subprocess
        subprocess.Popen(["xdg-open", str(path)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    return 0


def _cmd_snapshot(args) -> int:
    from .snapshot import read, write
    if args.rebuild:
        write(Store(CONFIG), CONFIG)
    doc = read(CONFIG)
    if doc is None:
        print("no snapshot yet — run 'worldmonitor once'", file=sys.stderr)
        return 1
    if args.full:
        json.dump(doc, sys.stdout, indent=2)
        print()
        return 0
    posture = doc["posture"]
    cov = doc["coverage"]
    print(f"{CALLSIGN} {doc['generated_at_iso']}  schema v{doc['schema_version']}")
    print(f"posture {posture['index']:.1f} {posture['level']}"
          f"  learning={posture['learning_mode']}"
          f"  maturity={posture['baseline_maturity']:.2f}")
    print(f"events {cov['events_total']:,}  span {cov['history_span_hours']:.1f}h"
          f"  forecast_ready={cov['forecast_ready']}")
    print("\nregions:")
    for h in doc["hotspots"]:
        print(f"  {h['region']:<12} {h['combined']:5.1f} {h['band']:<9}"
              f" event={h['event_score']:5.1f} 24h={h['trend_24h']:+5.1f}")
    print("\nanomalies:")
    for a in doc["anomalies"][:8]:
        flag = " (weak)" if a.get("weak") else ""
        print(f"  {a['direction']:<5} {a['region']:<12} {a['category']:<14}"
              f" z={a['z']:+5.1f} base_conf={a['baseline_confidence']:.2f}{flag}")
    if not doc["anomalies"]:
        print("  none beyond 2 sigma")
    return 0


def _cmd_stats(args) -> int:
    store = Store(CONFIG)
    totals = store.totals()
    print(f"database: {CONFIG.db_path}")
    print(f"events:   {totals['events']:,}")
    if totals["first_ts"]:
        print(f"span:     {time.strftime('%Y-%m-%d %H:%M', time.gmtime(totals['first_ts']))}"
              f" .. {time.strftime('%Y-%m-%d %H:%M', time.gmtime(totals['last_ts']))} UTC")
    for source, count in sorted(totals["by_source"].items(), key=lambda kv: -kv[1]):
        print(f"  {source:<10} {count:>8,}")
    print("\ncollectors:")
    for c in store.collector_states():
        state = "ERROR" if c["last_error"] else "ok"
        last = time.strftime("%H:%M:%S", time.gmtime(c["last_run"])) if c["last_run"] else "never"
        print(f"  {c['name']:<10} {state:<6} last={last} new={c['last_count']}"
              f" total={c['total_count']}"
              + (f"  {c['last_error']}" if c["last_error"] else ""))
    return 0


def _cmd_prune(args) -> int:
    removed = Store(CONFIG).prune(args.days)
    print(f"pruned {removed} events older than {args.days or CONFIG.retention_days}d")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="worldmonitor",
        description=f"{CALLSIGN} — global signal monitor v{__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("once", help="run every collector once, publish a snapshot").set_defaults(fn=_cmd_once)

    p_run = sub.add_parser("run", help="poll loop (foreground)")
    p_run.add_argument("--cycles", type=int, default=None)
    p_run.set_defaults(fn=_cmd_run)

    p_bf = sub.add_parser("backfill", help="bootstrap history from static archives")
    p_bf.add_argument("--hours", type=int, default=24, help="GDELT hours to pull")
    p_bf.set_defaults(fn=_cmd_backfill)

    p_dash = sub.add_parser("dash", help="live terminal dashboard")
    p_dash.add_argument("--standalone", action="store_true",
                        help="also run the poller in-process")
    p_dash.add_argument("--no-boot", action="store_true", help="skip boot sequence")
    p_dash.add_argument("--duration", type=float, default=None)
    p_dash.set_defaults(fn=_cmd_dash)

    p_web = sub.add_parser("web", help="bake the cinematic HTML dashboard")
    p_web.add_argument("--open", action="store_true", help="open it in a browser")
    p_web.set_defaults(fn=_cmd_web)

    p_search = sub.add_parser("search", help="full-text + facet search over the corpus")
    p_search.add_argument("query", nargs="?", default="")
    p_search.add_argument("--days", type=float, default=7.0)
    p_search.add_argument("--source", action="append")
    p_search.add_argument("--region", action="append")
    p_search.add_argument("--category", action="append")
    p_search.add_argument("--entity")
    p_search.add_argument("--limit", type=int, default=25)
    p_search.add_argument("--urls", action="store_true", help="print source links")
    p_search.add_argument("--json", action="store_true")
    p_search.set_defaults(fn=_cmd_search)

    p_ent = sub.add_parser("entity", help="dossier for one entity")
    p_ent.add_argument("entity")
    p_ent.add_argument("--days", type=float, default=7.0)
    p_ent.add_argument("--json", action="store_true")
    p_ent.set_defaults(fn=_cmd_entity)

    p_cmp = sub.add_parser("compare", help="two entities side by side")
    p_cmp.add_argument("a")
    p_cmp.add_argument("b")
    p_cmp.add_argument("--days", type=float, default=7.0)
    p_cmp.add_argument("--json", action="store_true")
    p_cmp.set_defaults(fn=_cmd_compare)

    p_fr = sub.add_parser("framing", help="how publisher groups word the same subject")
    p_fr.add_argument("entity")
    p_fr.add_argument("--days", type=float, default=7.0)
    p_fr.add_argument("--axis", choices=["outlet_kind", "outlet_country"],
                      default="outlet_kind")
    p_fr.add_argument("--json", action="store_true")
    p_fr.set_defaults(fn=_cmd_framing)

    p_sp = sub.add_parser("spikes", help="entities running above their own baseline")
    p_sp.add_argument("--hours", type=float, default=24.0)
    p_sp.add_argument("--baseline", type=float, default=7.0)
    p_sp.add_argument("--kind", choices=["country", "actor", "outlet"],
                      default="country")
    p_sp.add_argument("--json", action="store_true")
    p_sp.set_defaults(fn=_cmd_spikes)

    p_ll = sub.add_parser("leadlag", help="cross-correlate two series at lags")
    p_ll.add_argument("--a", required=True, help="e.g. entity=IRAN or category=conflict")
    p_ll.add_argument("--b", required=True, help="e.g. source=rss,region=MIDDLE_EAST")
    p_ll.add_argument("--days", type=float, default=7.0)
    p_ll.add_argument("--bucket", type=float, default=1.0, help="bucket hours")
    p_ll.add_argument("--max-lag", type=int, default=12)
    p_ll.add_argument("--json", action="store_true")
    p_ll.set_defaults(fn=_cmd_leadlag)

    p_br = sub.add_parser("brief", help="markdown intelligence brief")
    p_br.add_argument("--entity", help="entity brief; omit for a situation brief")
    p_br.add_argument("--days", type=float, default=2.0)
    p_br.add_argument("-o", "--out")
    p_br.set_defaults(fn=_cmd_brief)

    p_serve = sub.add_parser("serve", help="run the research console (loopback only)")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8788)
    p_serve.set_defaults(fn=_cmd_serve)

    p_idx = sub.add_parser("index", help="index unsearched events")
    p_idx.add_argument("--reconcile", action="store_true",
                       help="repair drift between events and the search index")
    p_idx.set_defaults(fn=_cmd_index)

    p_snap = sub.add_parser("snapshot", help="show or dump the published snapshot")
    p_snap.add_argument("--full", action="store_true", help="dump raw JSON")
    p_snap.add_argument("--rebuild", action="store_true", help="recompute first")
    p_snap.set_defaults(fn=_cmd_snapshot)

    sub.add_parser("stats", help="store and collector health").set_defaults(fn=_cmd_stats)

    p_prune = sub.add_parser("prune", help="apply retention")
    p_prune.add_argument("--days", type=int, default=None)
    p_prune.set_defaults(fn=_cmd_prune)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
