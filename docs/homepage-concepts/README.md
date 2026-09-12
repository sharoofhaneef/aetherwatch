# AETHERWATCH — Stage 0 homepage directions

Design studies, not implemented application screens. Owner approval pending. Values are frozen from the owner's 12 September 2026 brief, not asserted as current telemetry. Built-in image_gen was used, one generation per concept.

## Change Receipt

Makes a quick delta check the entire purpose of Home.

Main tradeoff: Needs browser-local visit state and a comparable prior snapshot; the first visit cannot provide a delta.

Desk-first · no map · arrival reveal then calm · progressive disclosure

![Change Receipt](01-change-receipt.webp)

## Watchfloor

Makes geographic context immediately available while keeping a readable development rail.

Main tradeoff: The map consumes most of the screen even when the important change is non-geographic.

World-first · map hero · continuously refreshed on publication · density switch

![Watchfloor](02-watchfloor.webp)

## Open Dossier

Turns the most material case update into a readable evidence dossier.

Main tradeoff: Editorial focus can obscure simultaneous developments elsewhere.

World-first · supporting map · arrival reveal then calm · progressive disclosure

![Open Dossier](03-open-dossier.webp)

## Comparison Board

Makes regional movement and collection limitations comparable at a glance.

Main tradeoff: Requires more numerical reading and provides less narrative context.

World-first · no map · continuously refreshed on publication · density switch

![Comparison Board](04-comparison-board.webp)

## Watch / Investigate

Keeps routine monitoring simple while giving deep analysis its own deliberate entrance.

Main tradeoff: Investigative context is one step away and the user must choose when to cross into it.

World-first Watch + desk-first Investigate · no Home map · calm arrival · two entry points

![Watch / Investigate](05-dual-entry.webp)

## Shared contract and assumptions

- Existing template palette and severity/certainty semantics govern every direction. Segoe UI for prose; Consolas, DejaVu Sans Mono, monospace for measurements. JetBrains Mono is omitted, not shipped. Generated typography is illustrative; exact token and font rendering belongs to implementation.
- No application code, routes, API, build toolchain or network assets are added. Gallery assets are local. Proposed shared destinations are Home, Explore, Daily impact, Investigate and Sources, with one search, knowledge cutoff and case/evidence vocabulary. Real URLs and back/forward behaviour remain future work.
- Change Receipt proposes browser-local last-reviewed snapshot.generated_at plus a comparable prior snapshot summary, keyed to this installation. Evidence arriving after that checkpoint would be found by ingestion time through a future read layer. Publication time alone is not a content delta. No checkpoint exists today, so the image shows first visit. Do not advance the checkpoint merely because a background refresh arrived. A new device/reset, unavailable comparison, or stale snapshot must say so.
- The 24-hour trends on Comparison Board are analyzer values, never last-visit changes.
- Watchfloor uses only the two supplied coordinate fixes, not an invented distribution of 500 points. Its geography is image-generated schematic context, not validated cartography; production must draw packaged coastlines and actual map_points. Dossier geography is context only. Category legend expansion must include all 14 category colours, eliminating fallback omissions.
- Arrival concepts propose the existing session-gated wordmark reveal, followed by a calm screen; no repeated boot interruption. Upstream LINK text must be tied to actual source state, never replayed as a fictional handshake. Honour reduced motion. Static images depict the settled state, not motion.
- Continuously live concepts refresh on actual snapshot publication; they do not fabricate streaming activity. Keep focus/selection stable and show stale collection explicitly.
- First visit is not “nothing changed”; weak signals are not strong alerts; incomplete escalation is not low escalation. An empty watch list is not a safety verdict. Evidence with unavailable retained text displays “Tracked news event” and accessible provenance.
- Case selection_reason supplies the displayed correction; it is not claimed to have occurred since the viewer's visit. Empty contrary_evidence is not proof that none exists.
- Coded dyad coverage uses the explicitly dated historical denominator 443 / 71,886, separate from snapshot coverage 72,806. Goldstein is an event-code score, not a probability or confidence.
- Posture remains a relative index with its method/caveat accessible: 0.5 top region + 0.5 mean(top5 regions), each region 0.40 prior / 0.60 event score; baseline maturity 0.99. No fabricated confidence or trend series.
- Full Stage 0 approval canvas (Investigate, Daily impact and fresh/stale/thin/empty state specimens) remains subsequent design work after homepage direction selection. These five studies do not claim the whole gate is complete.

