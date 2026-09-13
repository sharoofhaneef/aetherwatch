# Sentinel — a live operations environment

**This file is the canonical copy of the governing design direction. Moved into version control
2026-09-13 (`PLAN-ABSORPTION.md` A0, finding F4).** It was written and approved 2026-09-12 and
lived until now at `~/.claude/plans/so-this-is-my-warm-bubble.md`, outside the repo — so the
direction every front-end decision cites could not be diffed, reviewed or recovered with the
code it governs. That original is retained as a stub pointing here; **edit this file, not it.**

Read this second, after `PLAN-ABSORPTION.md`, which sequences the surface consolidation that
this plan's Stage B started.

## Stage status

| stage | what | status |
|---|---|---|
| A | Tokens and the shared layer | ☑ done — `web/shared/tokens.css`, mounted at `/shared` |
| B | The command environment, on real data | ☑ done — `web/command/` at `/command` |
| C | Her — launch sequence and persistent presence | ☑ done 2026-09-13 (Sentinel frontend) |
| D | Real geography | ☑ done 2026-09-13 — `docs/VERIFY-geography.md` |
| E | The wiring | ☑ done 2026-09-13 — `docs/VERIFY-sentinel-wiring.md` |
| F | Cleanup | ☑ done 2026-09-13 — `docs/VERIFY-prototype-cleanup.md` |
| G | `Knowledge`, on graphify | ☐ not started |
| H | `Automation` | ☐ not started |
| I | `Projects` | ☐ not started |

**Two residues carried out of B–F, recorded so they are not mistaken for finished work:**

- The prototype's **10 hardcoded region centres** (`web/prototype/app.js:6,39`) were left in
  place by Stage F. That surface is scheduled for absorption into `/command`, which already has
  true coordinates from Stage D. Fixing them rather than absorbing them is an open owner
  decision.
- Stage E deliberately did **not** make the digest an always-on system-prompt injection
  (measured at 331 tokens, 11.8% of the 2,800-token budget) and did **not** make
  `digest.warnings[]` an escalation channel. Both are recorded with their reasons in
  `docs/VERIFY-sentinel-wiring.md`.

## Context

The owner supplied a cinematic still ("SENTINEL GLOBAL INTELLIGENCE") as a **direction, not a
spec**. The job is to take its design language and build a real, living environment out of
what these two projects actually have:

- **Sentinel** — `C:\Users\sharo\local-ai-chat`. The application you *launch*: FastAPI +
  pywebview (WebView2) on `127.0.0.1:8743`, Ollama `qwen2.5-coder:7b`, 3-tier memory, 12
  tools, and offline voice already installed (piper TTS, faster-whisper STT, openWakeWord).
- **Aetherwatch** — `C:\Users\sharo\Desktop\world monitor`. The intelligence engine: 72,806
  events, 12 collectors, 5,332 cases, ~66,000 real coordinates, and a digest already sized
  for Sentinel's model.

### Reference material supplied

| File | What it is |
|---|---|
| `ChatGPT Image Sep 12, 2026, 06_25_25 PM.png` (Downloads) | The first still — "SENTINEL GLOBAL INTELLIGENCE", an OSINT command room. Establishes the **visual language**. |
| `AVATAR/AVATAR_1.webp` (1672×941) | **A second full design reference — the actual Sentinel home screen.** Read this as the primary IA reference; it supersedes several assumptions below. |
| `AVATAR/AVATAR_2.png` (1145×1374, RGBA) | **The launch portrait.** Front-facing, symmetrical, arc rings around the head, a forehead point and a throat reactor ring. Exactly the asset Stage C needed. Kept lossless because it is a production asset; everything else is WebP. |

**Both avatar files are translucent layers with no fully opaque pixel** — alpha runs 2–252
across `AVATAR_1` and 0–252 across `AVATAR_2`. They read correctly only over a dark ground and
wash out badly over white. Any surface using them must paint its own dark background first
rather than relying on a default; do not judge them in a viewer that composites over white.

**`AVATAR_1.png` reframes the product.** It shows Sentinel as a **personal AI**, not an
intelligence command centre: she is a large holographic head on a projector pedestal, dead
centre, asking *"HOW CAN I HELP YOU TODAY?"*, with an **"Ask me anything…"** composer beneath
her carrying a mic, waveform, expand and settings controls. The nav is seven personal items —
**Home · Chat · Research · Projects · Automation · Knowledge · System** — a right-hand
`SYSTEM STATUS` stack, local date/time/weather top-right, and a globe demoted to ambient
background. Branding reads `SENTINEL / YOUR PERSONAL AI`, *"Ideas. Systems. A Brighter You."*,
*"Always here. Always learning."*

This **confirms the core architecture** — Sentinel is the environment, Aetherwatch is a faculty
it reads — but it relocates Aetherwatch: the world intelligence lives behind **Research**, one
item among seven, not the whole product. Conversation is the primary interaction.

**The identity that resolves both projects:** Sentinel is the environment; Aetherwatch is the
world-intelligence faculty it reads. That is already how the code is written — Aetherwatch's
own source calls its consumer "the sentinel layer" (`snapshot.py:3`, `analyzer.py:6`,
`pyproject.toml:4`) and publishes a digest for it. Nothing in Sentinel has ever read it. Wiring
that is what makes the two one product.

### Decisions taken

1. **Honest substitution** — invented panels become the nearest real metric, not fiction.
2. **Wire the digest into Sentinel** this pass.
3. **Build on real data first** — seven concepts have been rejected; the eighth is live code.
4. **It is a live OS.** Animation is part of the direction: majority functional, one or two
   moments purely cinematic.
5. **She is the centre.** An avatar greets you at launch, before the home view, and persists
   through the app. Hybrid art; she speaks and listens.

---

## What the reference is actually for

Do not transpose it panel-by-panel. Take the **language**:

- **Depth over decoration.** Near-black blue-black ground, glass panels floating at different
  z-depths, soft outer glow, a faint grid that fades out. Content sits *in* an environment.
- **Instrument density without noise.** Many small labelled readouts, wide-tracked all-caps
  micro-type, generous dark space between clusters.
- **A living centre.** One large presence holds the middle; everything else is peripheral
  instrumentation arranged around it.
- **Editorial confidence.** Big light-weight numbers, a motto layer at the edges, a signed feel.
- **Blue as light, not paint.** The palette is mostly one near-black with light *emitted* by
  accents — measured from the still: `#1968b6`, `#3e9ac1`, `#99d8fc`, `#bce3ed`, with teal
  `#2e977a` for live states, gold `#906839` as restraint, red `#a43c45` sparingly.

What to **reject** from it: `QUANTUM LAB`, `AI CORE`, `NANO-FLUID PROCESSING`, `NEURAL MATRIX`,
`VERSION 7.3`, `CLEARANCE LVL 5`, `SECURE NETWORK`, `RISK INDEX +12%`, `PREDICTIVE OUTCOMES
62/28/10`, `OP-ORION / OP-HELIOS / OP-NEXUS`, and the assistant's line *"Threat pattern
identified in sector 7 — deploy OSINT agents."* There is no sector 7, no satellite, no agents,
and no forecaster. See **What she may say**.

---

## Workflow and intent

**Corrected by `AVATAR_1.png`.** An earlier draft proposed an OSINT-operator workflow with six
intelligence workspaces. The home screen shows something simpler: a **personal AI,
conversation-first**. She asks what you need; you ask her anything. Everything else is a
faculty she can reach.

So the arrival is: **she greets → "how can I help you today?" → you ask → she answers, using a
faculty if she needs one.** Aetherwatch's world intelligence sits behind **Research**; its own
internal views (overview, cases, patterns, sources) become screens *within* that faculty — one
level down, not at the top.

**`Research` scope: world intelligence only for now, but built to grow.** Owner-confirmed. It
later widens to other subjects of research — documents, the web, your own files — so do not
hard-code Aetherwatch as the identity of the view. Two consequences for Stage B:

- Give `Research` a **subject layer above the Aetherwatch views**, even while there is exactly
  one subject. A single-item switcher today is a few lines; retrofitting one into a shell that
  assumed one subject is a rewrite.
- Keep `/command` naming and routing **about the research surface, not about world data** —
  Aetherwatch is a *source* inside `Research`, not its definition. This also keeps a clean
  boundary against `Knowledge`, which holds what she has learned rather than what she can
  look up.

### Nav: ship four, grow to seven

The reference shows seven items. **Build four now: `Home · Chat · Research · System`.** Home,
Chat and System are reskins of things that exist; Research is Aetherwatch, which is already
fully built and needs only a shell and the digest wiring. That is a complete product in the new
direction with the integration done, and it is by far the highest value per unit of work.

**Show only the four.** Seven items with three inert is this project's own documented failure
mode — `PLAN-platform.md:362`: *"Unreachable UI was the symptom nobody read."* The layout does
not change when the remaining three arrive.

Deferred, in this order, with the reason each waits:

| Item | Why it waits | What exists today |
|---|---|---|
| `Knowledge` | Next. Built as a **graph** — see below | `memories` table with embeddings + cosine search; a 4-tab drawer |
| `Automation` | Its best trigger source is Aetherwatch's `digest.warnings[]`, which does not exist until Stage E | `reminders(id, text, due_at, created_at, status)` — one-shot, time-only: no recurrence, no trigger, no action. Plus `run_command` gated by a 584-line PowerShell allowlist, which is the risky half already solved |
| `Projects` | Last. The only one that forces migrations, and nothing exists to group until the two above do | Nothing. `sessions(id, title, model, created_at, updated_at, messages)` has no folder, tag or parent column; project-scoped memory needs a scope column on `memories`; project context competes for the 2,800-token input budget |

Flat cost per item, on top of the above: no component system and no build step, so each is new
hand-written HTML in `index.html` plus a new global-scope script plus CSS, respecting load order.

Trust stays first-class but moves: collector health, licence and archive permission live in
Research's own sources view and roll up into `System`.

### Knowledge as a graph, not a vector index

**Owner direction: graph, not chunk-and-embed — and the tool is
[`Graphify-Labs/graphify`](https://github.com/Graphify-Labs/graphify), supplied by the owner.**

*Correction, 2026-09-12: an earlier draft of this plan concluded no such tool existed and that
we should build the graph ourselves in SQLite. That was wrong. The PyPI package is `graphifyy`
(double-y) — the README explicitly warns that other `graphify*` names are unaffiliated, which
is why searching `graphify` / `graphify-agent` / `graphify-core` returned 404s. The project is
Apache-2.0, Python, ~117k stars, YC S26, last pushed the same day this was written.*

**What it is.** `uv tool install graphifyy` then `graphify install` registers a `/graphify`
skill with the assistant; `/graphify .` maps code, docs, PDFs, images and video into a
knowledge graph and writes three files: `graph.html` (clickable force-directed view),
`GRAPH_REPORT.md`, and `graph.json` (the queryable artifact). CLI verbs: `graphify explain <node>`,
`graphify path A B`, `graphify query "<question>"`.

**Why it fits this project unusually well:**

- **Every edge is tagged `EXTRACTED` (explicit in the source) or `INFERRED` (resolved by
  graphify).** That is precisely the provenance discipline the honesty rules demand, and it maps
  straight onto the existing `OBSERVED` / `MEASURED` / `PROVISIONAL` ladder. It satisfies
  `PLAN-interface.md:41` — *"co-mention is never shown as causation"* — natively rather than by
  our convention.
- **Code is parsed deterministically with tree-sitter AST across ~40 languages — no LLM, zero
  credits, nothing leaves the machine.** This removes the risk flagged earlier: a local 7B doing
  relation extraction would have been unreliable, and now it does not have to.
- **The semantic pass over docs and media runs on Ollama.** `graphifyy[ollama]`,
  `--backend ollama`, `OLLAMA_BASE_URL` defaulting to `http://localhost:11434` — the exact
  endpoint Sentinel already uses. **ADR-0003 (Ollama only, no cloud keys) is preserved.** Note
  `GRAPHIFY_OLLAMA_KEEP_ALIVE=0` to unload between chunks, which matters on a 4 GB card.
- **`# NOTE:` / `# WHY:` comments and ADR/RFC citations become first-class nodes linked to the
  code.** Both codebases keep their rules in docstrings and ADRs, so this indexes the layer that
  actually carries the constraints.
- **Not a vector index**, by design — so the earlier "vectors find the door, the graph walks the
  house" note does not apply to it. `graphify query` resolves a plain-language question into a
  scoped subgraph itself.

**Three distinct jobs — adopt it for two, keep a boundary on the third.**

1. **Dev tooling for this redesign — adopt immediately, before Stage A.** This costs nothing and
   pays back at once. Both codebases are genuinely hard to traverse: Aetherwatch has five
   unmerged front ends, an `app.js` of 77 lines whose longest is 2,681 chars, a `style.css` whose
   line 1 is 12,910 chars, and 423 hex literals; Sentinel has nine global-scope scripts with
   load-order coupling and no component system. A graph answers exactly the questions this work
   keeps asking — what reads `posture.index`, what breaks if the obsidian palette layer is
   retired, how `digest.py` connects to the prototype.
2. **`Research` over documents, PDFs and files — strong fit.** This is the faculty that grows
   past world intelligence, and graphify is the mechanism for the "other subjects" case.
3. **`Knowledge` — hybrid, with a clear seam.** Graphify maps *source material* on demand into
   `graph.json`. Her `Knowledge` must accrete *from conversation*, incrementally, as she learns.
   Those are different jobs: do not force conversational memory into graphify's model, and do not
   rebuild graphify's file graph in SQLite. The shape to aim for — graphify owns the graph over
   files, code and docs; the existing `memories` table (with its `nomic-embed-text` cosine path)
   owns what she learns in conversation; the `Knowledge` view presents both as one surface. The
   embedding path still earns its place *there*, even though graphify does not need it.

**How Sentinel reaches it.** Sentinel has no MCP client (verified: no `mcp` references anywhere
in `local-ai-chat`), so do not make it one. Graphify exposes a stdio MCP server
(`python -m graphify.serve graphify-out/graph.json`, tools `query_graph`, `get_node`,
`get_neighbors`, `shortest_path`) and an HTTP transport, but the cheapest path that matches
Sentinel's architecture is a **new entry in `tools.py`'s `DEFINITIONS` + `REGISTRY`** that either
shells out to the `graphify` CLI or reads `graph.json` directly in Python. Decide whether it
belongs in `confirm_required`: it is local and read-only, so un-gated like `read_file` is
defensible.

**Cautions to carry.** The project is five months old and moving fast — pin the version. The
always-on background-indexing product is the hosted platform at graphify.com, not the OSS CLI,
so design against the CLI's on-demand model. And `graph.json` is a build artifact: decide where
it lives and what refreshes it, rather than letting it go stale silently — a stale graph
presented as current is the same class of error as a stale snapshot reading as calm.

**Aetherwatch's own graph shape still matters.** The workstation already defines `entity` and
`relationship` record kinds, append-only and undeletable via triggers, with
`/api/workstation/v1/graph/{case_id}` returning `{nodes, edges, legend, bounded}` — and **zero
rows** today. That stays the representation for *evidence* relationships inside cases, which is
a different graph from graphify's map of the source tree. Keep them separate and say which is
which in the UI.

---

## Brand and identity

- **Names.** `SENTINEL` is the environment and the agent (Sentinel's config already carries
  `agent_name`, so she needs no new name — she *is* Sentinel). `AETHERWATCH` is the engine,
  credited where its data appears.
- **Mark.** The angular chevron from the still's top-left, owner's own. Drawn as SVG so it can
  carry the launch animation.
- **Tagline.** `YOUR PERSONAL AI` — from both avatar files, and the clearest statement of what
  this is. It replaces the first still's `GLOBAL INTELLIGENCE` framing at the top level.
- **Motto layer.** From the supplied art: *"Ideas. Systems. A Brighter You."*, `IDEAS / SYSTEMS
  / SOLUTIONS / TOGETHER`, *"A more productive you, a brighter tomorrow"*, *"Always here.
  Always learning."* From the first still: *"A safer tomorrow through deeper understanding"*,
  `HUMAN INSIGHT / MACHINE ADVANTAGE`, *"Intelligence is a force for good."* These assert
  nothing factual, so they are free to use as quiet edge-type, the way both references do.
  **Two rules:** a motto never sits adjacent to a measurement, where it could be read as a
  claim about that number; and *"Always learning"* must not appear next to the memory panel,
  where it would imply continuous training rather than stored notes.
- **Typographic voice.** System fonts only, no downloads: `Bahnschrift` (geometric technical
  sans, ships on Windows 11) for instrument labels and nav, `Segoe UI Variable` for prose,
  `Cascadia Code` for time, coordinates and measurements. Mono is for numbers only — nothing
  else. Large numbers in a light weight; labels all-caps, tracked wide, small.

---

## She — the avatar

**At launch.** The application you launch is Sentinel (`run.bat` → `pythonw app.py` →
pywebview window), so the launch sequence lives in **Sentinel's frontend**. She appears,
greets by voice, the environment assembles around her, then settles into the home view.
Target ~3–4s, **skippable on any key or click**, and it must never block a returning
operator who just wants the screen.

**On Home, she is the centre — not a corner presence.** `AVATAR_1.png` settles the question I
had asked about what holds the middle: she does. A large holographic head on a projector
pedestal, concentric light rings beneath her, the composer directly below. The globe is
demoted to ambient background. In the other views she reduces to a compact presence in the
shell.

**Art pipeline (hybrid) — the asset is now supplied.**
- **Launch + Home hero:** `AVATAR/AVATAR_2.png`, 1145×1374 RGBA. Front-facing and symmetrical,
  which is what makes it animatable: the arc rings, forehead point and throat reactor ring are
  all separable overlays. Composite the portrait with **drawn SVG rings on top**, so the rings
  can rotate, breathe and respond to her state while the face itself stays still.
- **Other views:** she is **drawn (SVG + CSS)**, derived from the portrait's forms, built on
  Sentinel's existing pure-CSS reactor (`frontend/avatar.css`, already carries idle / working /
  speaking / listening). Resolution-free, theme-able, costs nothing per frame.
- A photoreal face repeated small in every view would fight the instrument aesthetic and could
  only animate by swapping renders.
- **The crop is decided and verified: `AVATAR_2.png` → `(0, 0, 1145, 880)`.** Rendered and
  checked — every baked word gone, face and all arc rings intact. The file carries real
  transparency (alpha 0–252), so it composites onto the app background with no matte.
  A rectangular crop cannot keep the shoulders *and* drop the type, because they overlap
  vertically; head-and-neck is the right trade, since the face and rings are the strong part and
  the rings are what animate.
- **No baked type ships.** Below y≈880 sit `SENTINEL / YOUR PERSONAL AI` (left) and `IDEAS /
  SYSTEMS / SOLUTIONS / TOGETHER` (right). Baked type cannot be selected or scaled, will not
  re-flow at other window sizes, visibly fights the live `--tech` font, and would double against
  the real chrome. All type is set live. `AVATAR_1.png` is a reference, not an asset — none of
  it ships as pixels.

**Voice.** Use what is already installed and wired — piper TTS, faster-whisper STT,
openWakeWord (`backend/tts.py`, `stt.py`, `wake_word.py`, `mic.py`). She greets at launch, can
read a brief aloud, and answers to the wake word. One caveat to verify early: Sentinel's own
ADR-0005 records that `getUserMedia` is unusable in WebView2, so **listening must go through
the existing backend mic path (`mic.py`), not a browser API.**

### What she may say — the one hard rule

Her speech comes from exactly three places:

1. **Real Sentinel output** (Ollama) grounded in `digest["text"]`.
2. **Templated state reports** built from real fields — the pattern `narrative.py` already
   uses, where every sentence is a template selected by the certainty flags.
3. **Nothing**, when neither is available.

She may be warm, brief, characterful. She may **not** assert a finding the digest does not
carry, quote a number without its certainty, or recommend an action the system cannot take.
When Aetherwatch is stale or disconnected she says so plainly — silence and warmth are both
fine, invention is not.

---

## Motion and behaviour

This supersedes `docs/PLAN-UNIFICATION.md:262-264` ("no boot sequence, no ticker, no blinking
in the shell"), on the owner's explicit direction. Record the supersession in
`docs/CODEX-HANDOFF.md` so it is not re-applied.

**Functional motion** (the majority — each one carries information):

| Moment | Motion |
|---|---|
| New evidence arrives | Card fades in at the feed head; the count ticks |
| A measurement changes | Digits roll to the new value; delta arrow resolves |
| Selection | Focus ring; inspector cross-fades; globe eases to the selection *(exists)* |
| Querying | Sweep across the panel being queried — never a global spinner |
| Globe | Drag inertia, eased zoom *(exists)*, opt-in `SCAN` cycle *(exists)* |
| Data state change | fresh → stale → thin → empty animate between, and stay visibly distinct |
| Sentinel thinking / speaking / listening | Reactor state machine *(exists, `avatar.css`)* |
| Tool run | Collapsed activity line *(exists, `chat.js:177`)* |
| Sentinel connect / disconnect | Presence resolves in or dims out |

**Cinematic motion** (the two):

1. **The launch sequence** — her arrival and the environment assembling.
2. **The globe's ambient life** — slow idle rotation, orbital ring drift, faint core shimmer.
   Continuous, atmospheric, carries no data.

**The one constraint that survives, because it is about honesty and not taste: motion must
never imply data is arriving when it is not.** A pulsing "LIVE" dot over a four-hour-old
snapshot is a false statement made in animation. So liveness motion is bound to actual events
(a row landing, a poll completing) and must look *different* from ambient motion. Ambient
drift is clearly ambient; arrival is clearly arrival. Honour `prefers-reduced-motion`
throughout — the existing stylesheet already does for the pin pulse.

---

## What the environment is built from

Verified live values, so panels start real rather than placeholder:

- **Posture** — `posture.index` **54.2 / HIGH**, five bands. Must carry its "relative dial for
  this installation, not an absolute danger measure" caveat *and* the disclosure that 40% of
  each regional score is a hand-set prior. This is the honest form of the reference's RISK INDEX.
- **Trend** — `hotspots[].trend_24h` (Africa **+41.2**), gated on `trend_status`; a `null`
  renders as "no comparison", never as 0%.
- **Real probabilities** — 1,499 Polymarket observations, labelled as traders' numbers, not
  measured likelihood. This is the only honest form of the reference's PREDICTIVE OUTCOMES.
- **Feed** — `top_events_1h` (deduped, capped 6/region) plus **1,174 RSS publisher images**,
  already cached at 360×240, with attribution and an explicit unavailable state.
- **Work in progress** — 5,332 cases, 51 rule assessments, **39 open evidence reviews**. Real
  states only; there is no named "operation" with an in-progress status anywhere in the codebase.
- **Certainty chips** — `OBSERVED` / `MEASURED` / `PROVISIONAL` from `briefing.cards[].certainty`.
  These replace the reference's invented `SITUATION: MONITORING` badge, which is precisely the
  failure `docs/homepage-concepts/revisions.json` records the image generator making twice.
- **Coverage** — 12 collectors with per-source status, licence and archive permission.

**Do not build:** any absolute threat level; any calibrated forecast (`skill_vs_naive` is
currently **−0.012**, worse than a naive mean); escalation quadrants as a headline
(`regions_scored` is **0** today — the panel must read *insufficient*, never *nominal*).

### The SYSTEM STATUS stack

`AVATAR_1.png` shows five rows — `AI CORE ONLINE`, `KNOWLEDGE BASE SYNCED`, `AUTOMATION READY`,
`SECURITY ACTIVE`, `SYSTEM HEALTH OPTIMAL`. Four of the five map to something real in Sentinel;
all five need renaming so they report rather than reassure:

| Reference row | Honest form | Real source |
|---|---|---|
| `AI CORE ONLINE` | Model reachable + loaded, named | `providers.py` `generation_state`, Ollama probe |
| `KNOWLEDGE BASE SYNCED` | Memory counts by kind + last extraction | `memory_store` (`profile`/`fact`/`episode`), `memory_worker` |
| `AUTOMATION READY` | Active reminders + heartbeat running | `reminders.py`, `heartbeat.py` |
| `SECURITY ACTIVE` | Confirm-gate on, allowed roots, command policy | `config.confirm_required`, `command_policy.py` |
| `SYSTEM HEALTH OPTIMAL` | Live VRAM / CPU / tok-s | `hardware_monitor.py`, already streaming on `/ws/stats` |

`OPTIMAL`, `SYNCED` and `READY` are verdicts, not readings — replace them with the measurement.
And **world intelligence needs a sixth row**: Aetherwatch reachable, with its snapshot age.
That row is where `SENTINEL / DISCONNECTED` finally becomes honest in the other direction.

### The weather card is cut — the world-state pill takes its slot

**Decided: drop `CARDIFF, UK · 16°C · Mostly Cloudy`.** It is the emptiest panel in the
reference and it carried three separate problems:

- **No location is stored anywhere.** Verified across `config.py` defaults, `config.json` and
  `config.example.json` — the only hit is a PowerShell `Get-Location` cmdlet in the command
  allowlist. Weather would need a new config field before it could even be asked for.
- **`fetch_url` is confirm-gated** (`confirm_required: [write_file, open_path, run_command,
  web_search, fetch_url]`), so a self-refreshing card cannot use the tool path. It would need a
  backend route making a standing un-gated outbound call, in an application whose docs emphasise
  local-only operation. That is a policy decision, not plumbing.
- **Aetherwatch cannot substitute local conditions.** Checked: `uk_flood` is the Environment
  Agency, **England only** (live rows are Norfolk, Tyne, Humber, Thames, Essex) — Wales is
  Natural Resources Wales and is not collected. `swpc` is space weather (planetary K-index),
  global not local.

**In its place, top-right: the world-state pill** — Aetherwatch posture and band with its
snapshot age. It makes the emptiest slot in the reference into the one that proves the
integration, and she already greets with real date and time, so nothing is lost. Weather is
roughly twenty lines of Open-Meteo (no API key, no attribution requirement) whenever it is
wanted, once a location field exists.

### The geography unlock

The current globe plots **one pin per region** from 10 hardcoded centres
(`prototype/app.js:6,39`). The corpus already holds real positions: **63,222** GDELT,
**1,854** USGS, **1,101** GDACS, **99** EONET — but **0** of 2,534 RSS rows. So:

- **Plot precisely** only coordinate-bearing sources.
- **Keep RSS regional** — lists and aggregates, never a precise pin
  (`docs/PLAN-interface.md:31`: never plot a coarse inferred location as an exact site).
- Keep the `LOCATION PRECISION` inspector field stating which case applies.
- Reuse the existing `ortho`/`flat`/`geoPath` pipeline and `coastlines.js` — that is genuine
  Natural Earth admin-0 geometry and worth keeping.
- **Gap to resolve:** `snapshot.map_points` carries only `{lat,lon,severity,category}`
  (`snapshot.py:82-89`) — no `uid`/`title`/`url`, so a plotted point cannot open its evidence.
  Extend it or query events directly. Do not fake the link.

---

## Sentinel integration

Verified: **zero wiring in either direction.** `SENTINEL / DISCONNECTED`
(`prototype/index.html:14`) is a hardcoded string, not a probe. There is **no `/api/digest`
route**. Nothing in `local-ai-chat` references Aetherwatch.

What already works: `data/digest.json` (4,906 bytes, rewritten every tick) whose `text` field
is a 1,179-char prompt-ready rendering capped at `TEXT_CAP = 1800` (`digest.py:52`)
*specifically because* Sentinel's `tools._cap()` truncates at 3,000 chars.

### The trap — read before writing code

`digest.json` is **4,906 bytes**, Sentinel's `read_file` caps at **3,000**, and `text` is the
**last key in the document** (`digest.py:385`). Handing the whole file to `read_file` truncates
away **exactly the `text` field and `case_briefing`** — inverting the intent that cap protects.
Parse the JSON on Sentinel's side and inject `digest["text"]`; never `read_file` the raw file.

### Changes

**Aetherwatch**
- Add `GET /api/digest` to `worldmonitor/api.py` (beside `/api/snapshot`, `api.py:69`), serving
  `cfg.digest_path`, loopback-only like the rest.
- Replace the hardcoded disconnected string with a real probe of `127.0.0.1:8743`, with three
  distinct states: connected · disconnected · unreachable.

**Sentinel**
- Add a `world_state` tool — one entry in `DEFINITIONS`, one in `REGISTRY`
  (`backend/tools.py:27-217,435-448`) — fetching `/api/digest`, parsing it, returning
  `digest["text"]` plus `posture` and `warnings`.
- Optionally append a `## World state` part in `backend/context.py:38-79` `assemble()`.
  **Budget check is mandatory:** `input_budget_tokens` is 2,800 and every injected character is
  subtracted from conversation history (`context.py:81`). At 1,179 chars ≈ 295 tokens that is
  ~10% of the budget. Measure before making injection always-on; the tool path costs nothing
  when unused and is the safer default.
- Broadcast new `digest.warnings[]` through `backend/heartbeat.py:16` so an escalation can reach
  her unprompted. This is what makes her feel alive without fabricating anything.

**Non-negotiable** (`docs/PLAN-interface.md:7,66,96`): Aetherwatch stays fully useful with
Sentinel disconnected, and Sentinel stays fully useful with Aetherwatch stopped. Each is
additive to the other, never load-bearing.

---

## Design tokens

One file, the only place a colour is defined, shared by both apps. Values measured from the
reference, not guessed. This supersedes the teal palette proposed at `PLAN-UNIFICATION.md:240-253`.

```css
/* worldmonitor/web/shared/tokens.css — mirrored into Sentinel's :root */
:root{
  color-scheme:dark;
  --bg:#05070c; --panel:#0a111c; --raised:#142f51; --line:#25334a;
  --ink:#e8eef8; --muted:#8fa4bd; --faint:#5d7180;
  --accent:#3f9ad8; --accent-hi:#99d8fc;  /* selection + interactive ONLY */
  --live:#2e977a;   /* live / positive / OBSERVED */
  --amber:#c89a5a;  /* degraded coverage, thin baseline — semantic, never decorative */
  --red:#a43c45;    /* supported urgent + error ONLY */
  --sans:"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
  --tech:"Bahnschrift","Segoe UI Variable Display",system-ui,sans-serif;
  --mono:"Cascadia Code",ui-monospace,Consolas,monospace;
  --s1:4px; --s2:8px; --s3:12px; --s4:16px; --s5:24px; --s6:32px; --r:4px;
}
```

`--accent` never means "bad"; `--amber` and `--red` are semantic only. **This forces one change
to the reference:** its red hotspot dots must become category-coloured, because colour may not
encode danger without a field behind it. Sentinel's `frontend/style.css:9-47` already uses an
equivalent single `:root` block, so it adopts these by renaming — no build step, edit and reload.

---

## Stages

**A — Tokens and the shared layer.** `worldmonitor/web/shared/tokens.css`; mirror names into
Sentinel's `:root`. Small, unblocks everything else.

**B — The command environment, on real data.** New surface
`worldmonitor/web/command/{index.html,app.js,style.css}`, mounted at `/command` alongside the
existing four (`api.py:31,217,218`). Live against current endpoints; touches no existing
surface, so nothing regresses. This is the shell that later absorbs the other five.
Must include the **four data states — fresh · stale · thin · empty** — plus the type and palette
specimen; that is the `PLAN-UNIFICATION.md:296-300` approval gate, and those states are where
every recorded display-layer failure lives.

**C — Her.** Launch sequence and persistent presence in Sentinel's frontend, on the existing
reactor. Needs the owner's portrait render to finish the launch moment; everything else
proceeds without it. Voice through the existing backend path.

**D — Real geography.** True coordinates for coordinate-bearing sources; resolve the
`map_points` identity gap; RSS stays regional.

**E — The wiring.** `/api/digest`, the `world_state` tool, the live connection probe, the
heartbeat warnings, and the token-budget measurement.

**F — Cleanup.** Fix the orphaned matrix drill-down (`prototype/app.js:68` —
`renderMatrixSelection` renders a header for a cell that no longer exists; confirmed
reproducible). Retire the three stacked `:root` palettes in `prototype/style.css:1,13,35`,
**preserving the obsidian layer's structural rules** (matrix, evidence photo, media queries),
which are still load-bearing even though its palette is dead.

### After the four nav items ship

**G — `Knowledge`, on graphify.** Install `graphifyy` with the `ollama` extra and point its
semantic pass at Sentinel's existing Ollama endpoint. Graphify owns the graph over files, code
and docs; the existing `memories` table plus its `nomic-embed-text` cosine path keeps owning
what she learns in conversation; the `Knowledge` view presents both as one surface and says
which is which. Reach it from Sentinel with a new `tools.py` `DEFINITIONS`/`REGISTRY` entry —
CLI shell-out or direct `graph.json` read — not by making Sentinel an MCP client. Decide what
refreshes `graph.json` so a stale graph never reads as current.

**H — `Automation`.** Trigger → condition → action. Extend `reminders` with recurrence and
event triggers; first event source is `digest.warnings[]` from Stage E. The action primitive
(`run_command` behind `command_policy.py`) already exists and is already gated.

**I — `Projects`.** Last, and the only stage that migrates existing tables: a grouping column on
`sessions`, a scope column on `memories`, and a decision about how project context shares the
2,800-token input budget.

---

## Verification

1. **Tests** — all five suites pass:
   `PYTHONPATH=. .venv/Scripts/python.exe tests/test_{digest,intelligence,replay,research_api,workstation}.py`
   (`pytest` is not installed in this venv; run the scripts directly).
2. **Colour discipline** — `grep -rE "#[0-9a-fA-F]{3,6}" worldmonitor/web/command/` hits only
   `tokens.css`. Contrast baseline: `prototype/style.css` currently has **423** hex literals
   against 9 custom properties.
3. **Four data states in a browser** — at `/command`, fresh / stale / thin / empty are visibly
   distinct (`PLAN-interface.md:92`), `weak` renders dimmed not hidden, and no empty panel reads
   as an all-clear.
4. **Motion honesty** — with a deliberately stale snapshot, confirm nothing animates in a way
   that suggests live arrival; confirm ambient and arrival motion are distinguishable; confirm
   `prefers-reduced-motion` quiets all of it.
5. **No invented precision** — no RSS record is plotted as a point; every plotted point traces
   to a row with non-null `lat`/`lon`.
6. **Digest round-trip** — `curl 127.0.0.1:8788/api/digest` returns `text` intact; then ask her
   a world question and confirm the answer comes from `digest["text"]`, not a truncated
   `read_file`.
7. **Token budget** — measure `_est_tokens(system)` before and after injection; confirm usable
   history remains within 2,800.
8. **Degraded modes** — stop Sentinel: `/command` stays functional, presence reads disconnected.
   Stop Aetherwatch: she still chats, and says the world data is unavailable rather than
   inventing it.
9. **WebView2** — verify `backdrop-filter`, the glass treatment and the launch animation render
   in the pywebview window (WebView2, not Chrome), and that voice runs through `mic.py` rather
   than `getUserMedia` (ADR-0005).

---

## Open items for the owner

**Settled, no longer blocking:**

- ~~One high-resolution portrait render~~ — supplied: `AVATAR/AVATAR_2.png`, crop
  `(0, 0, 1145, 880)`.
- ~~Nav scope~~ — ship four (`Home · Chat · Research · System`); `Knowledge` → `Automation` →
  `Projects` deferred in that order.
- ~~Weather card~~ — cut; the world-state pill takes the slot.
- ~~Knowledge approach~~ — graph, not vector index.
- ~~Which graphify~~ — [`Graphify-Labs/graphify`](https://github.com/Graphify-Labs/graphify),
  PyPI `graphifyy`, run with the Ollama backend. Adopt it as dev tooling **before Stage A**.
- ~~`Research` scope~~ — world intelligence only for now, built with a subject layer so it can
  grow.

**Still open:**

- **Uncommitted baseline.** `HEAD` is `cf2b4d8` with 5 modified files and 6 untracked paths (the
  obsidian/matrix/image work, plus `AVATAR/`) sitting unstaged. Worth committing or setting aside
  before this starts, so the redesign has a decided base.
- **The merge.** This keeps two apps sharing one design system. Her living at launch implies the
  desktop window is the real shell, so a single merged window is the natural end state — but
  that is a later stage, not this one.
