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
    from .intelligence import bootstrap, publish
    bootstrap(d.store)
    publish(d.store)
    from .workstation import maintenance
    maintenance(d.store)
    # Same order as Daemon.tick: harvest before the write, or a one-shot run
    # publishes a briefing whose cards can never carry a photo.
    from . import media
    try:
        media.harvest(d.store, CONFIG, log=print)
    except Exception as exc:
        print(f"media harvest failed: {type(exc).__name__}: {exc}")
    from .snapshot import build, write
    doc = build(d.store, CONFIG)
    path = write(d.store, CONFIG, doc=doc)
    print(f"snapshot -> {path}")
    from .digest import write as write_digest
    dpath = write_digest(CONFIG)
    if dpath:
        print(f"digest   -> {dpath}")
    # `once` published but never baked, which is how dashboard.html came to sit
    # six days behind the snapshot beside it. Reuses the doc; never fatal.
    from .web import bake
    try:
        print(f"dashboard -> {bake(d.store, CONFIG, snapshot=doc)}")
    except Exception as exc:
        print(f"dashboard bake failed: {type(exc).__name__}: {exc}")
    return 0


def _cmd_run(args) -> int:
    from .daemon import Daemon
    Daemon(CONFIG).run(cycles=args.cycles)
    return 0


def _cmd_backfill(args) -> int:
    from .backfill import run
    run(hours=args.hours, cfg=CONFIG)
    from .snapshot import build, write
    store = Store(CONFIG)
    doc = build(store, CONFIG)
    write(store, CONFIG, doc=doc)
    from .digest import write as write_digest
    write_digest(CONFIG)
    from .web import bake
    try:
        bake(store, CONFIG, snapshot=doc)
    except Exception as exc:
        print(f"dashboard bake failed: {type(exc).__name__}: {exc}")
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


def _instant(text: str) -> float:
    """argparse type for a knowledge cutoff: epoch or ISO 8601."""
    from .replay import parse_instant
    try:
        return parse_instant(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not an instant: {text!r} ({exc})")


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


def _cmd_escalate(args) -> int:
    from .escalation import analyze_escalation
    r = analyze_escalation(Store(CONFIG))
    if args.json:
        return _print_json(r)
    cov = r["coverage"]
    print(f"escalation axis — {time.strftime('%Y-%m-%d %H:%MZ', time.gmtime(r['as_of']))}"
          f" ({r['as_of_note']})")
    print(f"{r['method']}\n")
    print(f"  {'region':<12} {'quadrant':<30} {'esc_z':>6} {'att_z':>6}"
          f" {'share':>7} {'base':>7} {'events':>7}")
    for x in r["regions"]:
        if x["status"] != "ok":
            continue
        att = "n/a" if x["gdelt_attention_z"] is None else f"{x['gdelt_attention_z']:.2f}"
        flag = " weak" if x["weak"] else ""
        print(f"  {x['region']:<12} {x['quadrant'] + flag:<30}"
              f" {x['escalation_z']:>6.2f} {att:>6}"
              f" {x['material_share']:>7.3f} {x['material_share_baseline']:>7.3f}"
              f" {x['events_current']:>7}")
    skipped = [x for x in r["regions"] if x["status"] != "ok"]
    if skipped:
        print("\n  not scored:")
        for x in skipped:
            print(f"    {x['region']:<12} {x['status']:<22} {x.get('note', '')}")
    print(f"\n  {cov['hours_short_of_slices']}/{cov['hours_in_window']} hours in the"
          f" window missed a GDELT slice; those hours are excluded from the volume axis")
    for note in r["notes"]:
        print(f"  - {note}")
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


def _cmd_dossier(args) -> int:
    from .dossier import entity_dossier, situation_dossier
    store = Store(CONFIG)
    text = (entity_dossier(store, args.entity, days=args.days) if args.entity
            else situation_dossier(store, days=args.days, cfg=CONFIG))
    if args.out:
        from pathlib import Path
        Path(args.out).expanduser().write_text(text)
        print(f"dossier -> {args.out}")
    else:
        print(text)
    return 0


def _cmd_serve(args) -> int:
    from .api import serve
    print(f"intelligence briefing -> http://{args.host}:{args.port}/  (ctrl-c to stop)")
    serve(host=args.host, port=args.port, collect=args.collect)
    return 0


def _cmd_index(args) -> int:
    store = Store(CONFIG)
    if args.reconcile:
        store.reconcile_index(log=print)
        return 0
    if args.regroup:
        from .intelligence import regroup
        regroup(store, log=print)
        return 0
    n = store.index_backlog(log=print)
    print(f"indexed {n} events for search")
    return 0


def _cmd_archive(args) -> int:
    """Archive one evidence row's permitted text, or expire what has aged out.

    `archive_status` is reported at /api/workstation/v1/health, so without an
    entry point the workstation reported on an archive nothing could fill.
    """
    from .workstation import archive_evidence, prune_archive
    store = Store(CONFIG)
    if args.prune:
        status = prune_archive(store)
        print(f"expired {status['deleted']} archived documents")
    elif args.evidence_id:
        try:
            status = archive_evidence(store, args.evidence_id)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
    else:
        print("give an evidence id, or --prune", file=sys.stderr)
        return 2
    print(f"archive: {status['bytes']} of {status['max_bytes']} bytes, {status['status']}")
    return 0


def _cmd_cleanup_reviews(args) -> int:
    """Report, and on `--apply` remove, the review markers the old walk amplified.

    Dry by default and loud either way. A migration that deletes tens of
    thousands of rows should never be something you can run by accident, and the
    counts are the whole point: `PLAN-ABSORPTION.md` A0 asks for before and after
    rather than a silent delete.
    """
    from .workstation_cleanup import VERSION, apply, backup, census

    store = Store(CONFIG)
    def show(label, c):
        print(f"  {label:7} records {c['records']:>7,}  "
              f"(review {c['reviews']:>7,}  delivery {c['deliveries']:>3,}  "
              f"other {c['other']:>3,})   edges {c['edges']:>8,}")

    with store._conn() as c:
        before = census(c)
    print(f"migration {VERSION}: amplified correction-review markers")
    print(f"  database   {CONFIG.db_path} ({CONFIG.db_path.stat().st_size/1e6:.0f} MB)")
    print(f"  markers span {before['review_span'][0]} -> {before['review_span'][1]}")
    show("before", before)
    print(f"  to delete  records {before['doomed_records']:>7,}  "
          f"edges {before['doomed_edges']:>8,}   (target is itself a review marker)")
    print(f"  to keep    {before['kept_reviews_on_delivery']} markers on a delivery, "
          f"{before['kept_reviews_on_assessment']} on an assessment; "
          f"the fixed walk can still produce both")
    if before['applied']:
        print(f"  already applied; nothing to do")
        return 0
    if not args.apply:
        print("\n  dry run: nothing was written. Re-run with --apply to migrate.")
        return 0
    if args.backup:
        started = time.time()
        dest = backup(CONFIG.db_path)
        print(f"\n  backup     {dest} ({dest.stat().st_size/1e6:.0f} MB, "
              f"{time.time()-started:.1f}s)")
    else:
        print("\n  backup     SKIPPED at your request")
    started = time.time()
    with store._conn() as c:
        result = apply(c)
    print(f"  deleted    records {result['records']:>7,}  edges {result['edges']:>8,}"
          f"   in {time.time()-started:.1f}s")
    with store._conn() as c:
        after = census(c)
    show("after", after)
    if after['doomed_records']:
        print(f"  WARNING: {after['doomed_records']} amplified markers remain")
        return 1
    return 0


def _cmd_migrate(args) -> int:
    """Promote the CAMEO fields out of `raw` into real columns.

    Constructing the Store already adds any missing columns; this fills them in
    for rows that predate them and then builds the indexes, in that order.
    """
    store = Store(CONFIG)
    before = store.cameo_coverage()
    print(f"gdelt rows: {before['gdelt_rows']}, populated: {before['populated']}")
    n = store.backfill_cameo(log=print)
    print(f"scanned {n} rows")
    if store.cameo_coverage()["missing"]:
        # Retention can recycle rowids under the watermark; heal by condition.
        store.repair_cameo(log=print)
    store.ensure_cameo_indexes()
    after = store.cameo_coverage()
    print(f"populated {after['populated']}/{after['gdelt_rows']} gdelt rows"
          f" ({after['fraction']:.4f})")
    if after["missing"]:
        # A gap here means rows were inserted by an older process while the
        # backfill ran. Say so rather than letting the escalation model average
        # over half-populated buckets.
        print(f"WARNING: {after['missing']} gdelt rows still unpopulated —"
              f" re-run after restarting the poller")
        return 1
    return 0


def _open_path(path) -> None:
    """Hand a baked file to the desktop. Best effort; never fatal.

    xdg-open exists only on Linux, and this project is developed on more than
    one platform now — a dashboard that bakes correctly and then dies on the
    convenience flag is a worse outcome than one that prints its path.
    """
    import subprocess
    import sys as _sys
    try:
        if _sys.platform == "darwin":
            cmd = ["open", str(path)]
        elif _sys.platform == "win32":
            import os
            os.startfile(str(path))  # type: ignore[attr-defined]
            return
        else:
            cmd = ["xdg-open", str(path)]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as exc:
        print(f"could not open it for you ({type(exc).__name__}); the path is above")


def _cmd_web(args) -> int:
    from .web import bake
    if args.at:
        from .replay import ReplayRefused, build_replayed_snapshot, parse_instant
        try:
            doc = build_replayed_snapshot(Store(CONFIG), CONFIG,
                                          parse_instant(args.at), force=args.force)
        except ReplayRefused as exc:
            _print_refusal(exc.feasibility)
            return 2
        # Baked under its own name: the poller owns dashboard.html and would
        # overwrite a replay written there within the minute.
        path = bake(cfg=CONFIG, snapshot=doc)
    else:
        path = bake(Store(CONFIG), CONFIG)
    print(f"dashboard -> {path}")
    if args.open:
        _open_path(path)
    return 0


def _print_refusal(f: dict) -> None:
    """Say why, in the order a person would ask it."""
    print(f"replay refused for {f['at_iso']}", file=sys.stderr)
    for r in f["reasons"]:
        print(f"  - {r}", file=sys.stderr)
    if f["sources"]:
        print("  per source over the baseline window "
              f"({f['window_start_iso']} .. {f['window_end_iso']}):", file=sys.stderr)
        for src in f["sources"]:
            print(f"    {src['source']:<12} {src['verdict']:<18}"
                  f" {src['hours_known_at']}/{src['hours_in_window_now']} hours,"
                  f" {src['rows_known_at']}/{src['rows_in_window_now']} rows",
                  file=sys.stderr)
    print("  --force renders it anyway; the refusal travels with the document",
          file=sys.stderr)


def _cmd_replay(args) -> int:
    """Recompute the report as of a past instant, or say why that is not possible.

    `analyze()` always took a `now`, so recomputing the past was nearly free —
    but it read the whole database while doing it. This path filters every read
    on `ingested <= at`, which is the difference between what happened by then
    and what this installation had collected by then.
    """
    from .replay import (ReplayRefused, build_replayed_snapshot, feasibility,
                         parse_instant)
    store = Store(CONFIG)
    try:
        at = parse_instant(args.at)
    except ValueError as exc:
        print(f"bad instant {args.at!r}: {exc}", file=sys.stderr)
        return 2

    if args.check:
        f = feasibility(store, CONFIG, at)
        if args.json:
            return _print_json(f)
        print(f"replay feasibility for {f['at_iso']}  ->  {f['verdict'].upper()}")
        print(f"  window {f['window_start_iso']} .. {f['window_end_iso']}"
              f"  ({f['window_hours']}h)")
        print(f"  {'source':<12}{'verdict':<20}{'hours':>12}{'rows':>16}")
        for src in f["sources"]:
            print(f"  {src['source']:<12}{src['verdict']:<20}"
                  f"{src['hours_known_at']:>5}/{src['hours_in_window_now']:<6}"
                  f"{src['rows_known_at']:>7}/{src['rows_in_window_now']:<8}")
        for r in f["reasons"]:
            print(f"  refused: {r}")
        for w in f["warnings"]:
            print(f"  warning: {w}")
        return 0 if f["ok"] else 1

    try:
        doc = build_replayed_snapshot(store, CONFIG, at, force=args.force)
    except ReplayRefused as exc:
        _print_refusal(exc.feasibility)
        return 2

    if args.json:
        return _print_json(doc)
    rp = doc["replay"]
    banner = "REPLAY" + ("  [FORCED PAST A REFUSAL]" if rp["forced"] else "")
    print(f"{banner} — as of {rp['at_iso']}, reading only rows ingested by then")
    p = doc["posture"]
    print(f"  posture {p['index']} {p['level']}"
          f"   events in corpus as of then: {doc['coverage']['events_total']}")
    for h in doc["hotspots"][:5]:
        print(f"    {h['region']:<12}{h.get('combined', 0):>7.1f}  {h.get('band','')}")
    for w in rp["warnings"]:
        print(f"  warning: {w}")
    for r in rp["reasons"]:
        print(f"  refused (forced anyway): {r}")
    print("  note: coverage.collectors is live health; it has no history to replay")
    return 0


def _cmd_media(args) -> int:
    """Repair and fill the briefing's thumbnail cache.

    Two separate jobs, because they fail for different reasons. `--backfill`
    re-reads the live feeds and patches image URLs onto RSS rows that were
    stored before the collector extracted them; it can only reach rows the feed
    still lists, so it heals recent history and nothing older. The harvest then
    downloads what is missing. Both are safe to re-run.
    """
    from . import media
    from .collectors.base import as_batch, load_all, registry
    store = Store(CONFIG)
    if args.backfill:
        load_all()
        events = as_batch(registry()["rss"]()).events
        pairs = [(e.uid, (e.raw or {}).get("image")) for e in events
                 if (e.raw or {}).get("image")]
        patched = store.set_rss_images(pairs)
        print(f"feed carries {len(pairs)}/{len(events)} items with a photo;"
              f" patched {patched} stored rows that had none")
    fetched = media.harvest(store, CONFIG, limit=args.limit,
                            hours=args.hours, log=print)
    cached = list(media.media_dir(CONFIG).glob("*.jpg"))
    total = sum(f.stat().st_size for f in cached)
    wire = store.wire_events(time.time() - args.hours * 3600, limit=300)
    with_url = sum(1 for e in wire if e.get("image"))
    print(f"downloaded {fetched} this run")
    print(f"cache: {len(cached)} thumbnails, {total / 1024:.0f} KB")
    print(f"wire window {args.hours:g}h: {len(wire)} items,"
          f" {with_url} carry a photo URL")
    return 0


def _cmd_series(args) -> int:
    """List the observation registry, or print one series.

    Reports an empty domain as empty rather than borrowing another domain's
    proxy — four of the six domains have no source yet, and the output has to
    say so plainly instead of implying coverage that does not exist.
    """
    store = Store(CONFIG)
    if args.id:
        rows = store.series_values(args.id, known_at=args.known_at)
        if not rows:
            print(f"no observations for {args.id!r}", file=sys.stderr)
            return 1
        meta = next((m for m in store.list_series() if m["series_id"] == args.id), {})
        note = " (as-of, filtered on ingested)" if args.known_at else ""
        print(f"{args.id} — {meta.get('label') or ''} [{meta.get('unit','?')}]{note}")
        for ts, value in rows[-args.limit:]:
            print(f"  {time.strftime('%Y-%m-%d %H:%MZ', time.gmtime(ts))}  {value:>14,.4f}")
        print(f"  {len(rows)} points")
        return 0

    entries = store.list_series(domain=args.domain, source=args.source)
    if args.json:
        return _print_json({"series": entries,
                            "coverage": store.observation_coverage()})
    cov = store.observation_coverage()
    print(f"{'series_id':<44}{'domain':<12}{'unit':<12}{'points':>7}  span")
    for e in entries:
        span = "—"
        if e["points"] and e["first_ts"] is not None:
            span = (f"{time.strftime('%m-%d %H:%MZ', time.gmtime(e['first_ts']))}"
                    f" .. {time.strftime('%m-%d %H:%MZ', time.gmtime(e['last_ts']))}")
        print(f"{e['series_id'][:43]:<44}{e['domain']:<12}{e['unit']:<12}"
              f"{e['points']:>7}  {span}")
    print()
    for domain in ("financial", "market", "tech", "geopolitics",
                   "military", "calamities"):
        c = cov.get(domain)
        if c:
            print(f"  {domain:<13} {c['series']:>4} series, {c['points']:>7} points")
        else:
            print(f"  {domain:<13}    no series — this domain has no source yet")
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


def _cmd_digest(args) -> int:
    """The snapshot reduced for the sentinel layer.

    Always rebuilt from the published snapshot before printing: the reduction
    is a pure function of a file that is already on disk, so serving a digest
    older than the snapshot beside it would be a staleness this command
    invented rather than reported.
    """
    from .digest import read, write
    if write(CONFIG) is None:
        print("no snapshot to reduce — run 'worldmonitor once'", file=sys.stderr)
        return 1
    doc = read(CONFIG)
    if doc is None:
        print("digest written but unreadable", file=sys.stderr)
        return 1
    if args.json:
        json.dump(doc, sys.stdout, indent=2)
        print()
        return 0
    print(doc["text"])
    print()
    print(f"-- {len(doc['text'])} chars, digest v{doc['digest_schema_version']}"
          f" from snapshot v{doc['snapshot_schema_version']}, written {doc['generated_at_iso']}")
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
    p_web.add_argument("--at", help="epoch or ISO 8601: bake the dashboard as"
                                    " this installation would have seen it")
    p_web.add_argument("--force", action="store_true",
                       help="bake even if the corpus cannot support the replay")
    p_web.set_defaults(fn=_cmd_web)

    p_rep = sub.add_parser(
        "replay", help="recompute the report as of a past instant")
    p_rep.add_argument("--at", required=True,
                       help="epoch or ISO 8601, e.g. 2026-09-06T12:00:00Z")
    p_rep.add_argument("--check", action="store_true",
                       help="report whether the corpus can support it, per"
                            " source, and stop")
    p_rep.add_argument("--force", action="store_true",
                       help="render past a refusal; the refusal stays attached")
    p_rep.add_argument("--json", action="store_true")
    p_rep.set_defaults(fn=_cmd_replay)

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

    # `brief` kept as an alias: it was the published name, and renaming a
    # command out from under anyone's script is not worth the tidiness.
    p_br = sub.add_parser("dossier", aliases=["brief"],
                          help="markdown intelligence dossier")
    p_br.add_argument("--entity", help="entity dossier; omit for a situation dossier")
    p_br.add_argument("--days", type=float, default=2.0)
    p_br.add_argument("-o", "--out")
    p_br.set_defaults(fn=_cmd_dossier)

    p_serve = sub.add_parser("serve", help="run the local intelligence application")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8788)
    p_serve.add_argument("--collect", action="store_true", help="collect public feeds in this process; do not use alongside a separate worldmonitor run")
    p_serve.set_defaults(fn=_cmd_serve)

    p_idx = sub.add_parser("index", help="index unsearched events")
    p_idx.add_argument("--reconcile", action="store_true",
                       help="repair drift between events and the search index")
    p_idx.add_argument("--regroup", action="store_true",
                       help="re-apply the current case grouping rule to evidence"
                            " already indexed; merge-only, and skips cases an"
                            " analyst has edited, assessed or put under watch")
    p_idx.set_defaults(fn=_cmd_index)

    p_arch = sub.add_parser("archive", help="archive one evidence row's permitted text")
    p_arch.add_argument("evidence_id", nargs="?",
                        help="evidence id, as returned by /api/workstation/v1/search")
    p_arch.add_argument("--prune", action="store_true",
                        help="expire archived documents past the retention window instead")
    p_arch.set_defaults(fn=_cmd_archive)

    sub.add_parser(
        "migrate", help="promote CAMEO fields out of raw into columns"
    ).set_defaults(fn=_cmd_migrate)

    p_esc = sub.add_parser(
        "escalate", help="escalation axis: what kind of events, not how many")
    p_esc.add_argument("--json", action="store_true")
    p_esc.set_defaults(fn=_cmd_escalate)

    p_media = sub.add_parser(
        "media", help="fill the briefing thumbnail cache")
    p_media.add_argument("--backfill", action="store_true",
                         help="patch image URLs onto RSS rows stored without one")
    p_media.add_argument("--limit", type=int, default=40,
                         help="max thumbnails to download this run")
    p_media.add_argument("--hours", type=float, default=6.0,
                         help="wire window to cover")
    p_media.set_defaults(fn=_cmd_media)

    p_ser = sub.add_parser(
        "series", help="observation registry: prices, probabilities, indicators")
    p_ser.add_argument("--id", help="print one series instead of the registry")
    p_ser.add_argument("--domain", help="filter by domain")
    p_ser.add_argument("--source", help="filter by collector")
    # `--as-of` was the name this shipped under and keeps working. The
    # canonical name is `--known-at`, because the analyzer already publishes an
    # `as_of` meaning the last complete bucket it anchored to — a different
    # thing, and one name per concept is worth the alias.
    p_ser.add_argument("--known-at", "--as-of", dest="known_at",
                       type=_instant, default=None,
                       help="epoch or ISO 8601: what was known then"
                            " (filters on ingested, never on event time)")
    p_ser.add_argument("--limit", type=int, default=20)
    p_ser.add_argument("--json", action="store_true")
    p_ser.set_defaults(fn=_cmd_series)

    p_snap = sub.add_parser("snapshot", help="show or dump the published snapshot")
    p_snap.add_argument("--full", action="store_true", help="dump raw JSON")
    p_snap.add_argument("--rebuild", action="store_true", help="recompute first")
    p_snap.set_defaults(fn=_cmd_snapshot)

    p_dig = sub.add_parser(
        "digest", help="the snapshot reduced to something an agent can read")
    p_dig.add_argument("--json", action="store_true", help="dump raw JSON")
    p_dig.set_defaults(fn=_cmd_digest)

    sub.add_parser("stats", help="store and collector health").set_defaults(fn=_cmd_stats)

    p_prune = sub.add_parser("prune", help="apply retention")
    p_prune.add_argument("--days", type=int, default=None)
    p_prune.set_defaults(fn=_cmd_prune)

    p_cr = sub.add_parser(
        "cleanup-reviews",
        help="report (and with --apply, remove) the amplified correction-review markers")
    p_cr.add_argument("--apply", action="store_true",
                      help="actually delete; without it this only reports")
    p_cr.add_argument("--no-backup", dest="backup", action="store_false",
                      help="skip the pre-migration backup (not advised)")
    p_cr.set_defaults(fn=_cmd_cleanup_reviews, backup=True)

    from .workstation_cli import register as register_workstation
    register_workstation(sub)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
