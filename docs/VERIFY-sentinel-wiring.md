# Stage E — the wiring, verified

Sentinel and Aetherwatch now read each other. This records what was built, what
was measured, and the three places the plan's Stage E was wrong about its own
premises — each corrected deliberately rather than silently.

Built in parallel with Stage C running in another session. Footprint was chosen
to avoid it: Stage C works in `local-ai-chat/frontend/*`, `backend/config.py`,
`backend/providers.py` and `app.py`; this touched none of them.

## What exists now

**Aetherwatch** (this repo)

| Piece | Where |
|---|---|
| `GET /api/digest`, parsed JSON | `worldmonitor/api.py:103` — already shipped in Stage B |
| Presence probe against Sentinel's route | `worldmonitor/web/command/app.js` `probePresence` |
| Reachability fallback | same file, `probeReachability` |

**Sentinel** (`C:\Users\sharo\local-ai-chat`)

| Piece | Where |
|---|---|
| The faculty: fetch, render, poll, announce | `backend/world_state.py` (new) |
| `world_state` tool, ungated | `backend/tools.py` — 13th tool |
| `GET /api/world/probe`, CORS to Aetherwatch only | `backend/server.py` |
| Poller started with the app | `backend/server.py` lifespan |
| Tests | `tests/test_world_state.py` (new), 22 cases |
| Capability row + gate rationale | `docs/SECURITY.md` |

## Three corrections to the plan

### 1. `digest.warnings[]` is not an escalation channel

The plan said to broadcast new warnings so *"an escalation can reach her
unprompted."* Reading `worldmonitor/digest.py:197` settles that it cannot:
every entry `_warnings()` can produce is a qualification about the **data** —
collectors erroring, history too thin, the reading gone stale, a replay in
progress. None is an event in the world. Pushing those into her chat would put
"collectors reporting errors" in her voice as news.

So warnings go to the instrument — a `world_state` event on the existing
heartbeat socket, which never becomes a toast — and the unprompted channel is
reserved for the posture **band** moving (HIGH → SEVERE), which is eventful,
measured and rare. It travels with `posture.caveat` attached, because the index
means nothing without it.

### 2. `digest.warnings[]` cannot report its own staleness, either

`_warnings()` computes age from the snapshot it is building, at build time, so
the age is always ~0 and the staleness warning never fires. The document then
sits on disk unchanged. **Measured: the live `data/digest.json` was 26 hours old
and carried `warnings: []`.** A consumer trusting `warnings` alone would have
presented a day-old reading with no qualification at all.

This is why `world_state.render()` computes age on the consumer side from
`as_of_iso` and states it in words, and why `STALE_AFTER_HOURS = 2` is mirrored
there rather than assumed to arrive in the payload. It is also a real gap on the
Aetherwatch side worth closing separately — the digest should qualify itself at
read time, not only at write time.

### 3. Context injection stays off — measured, not assumed

The plan required measuring before making `context.assemble()` injection
always-on. Measured against the live digest:

| | tokens |
|---|---|
| `input_budget_tokens` | 2800 |
| System prompt today | 487 |
| World-state part | **331** (1,304 chars) |
| System prompt if injected | 818 |
| Usable history today | 2313 |
| Usable history if injected | 1982 |

331 tokens is **11.8% of the whole budget**, spent on every turn, for something
relevant to a small fraction of them — and it would arrive flagged stale on most
of them. `context.py` is therefore unchanged and the tool path is the answer,
exactly as the plan's own "safer default" reasoning suggested.

## The probe, and why the opaque fetch survives

The old probe fetched Sentinel's **root** with `mode: 'no-cors'`. That response
is opaque, so the `X-Sentinel-World-State` header it looked for was unreadable
and the panel could never say more than "reachable". Sentinel now serves
`/api/world/probe`, which reports what its own poller last measured and grants
this origin permission to read the header — GET only, no credentials, the
Aetherwatch origin only, and no `CORSMiddleware` anywhere near the rest of the app.

One consequence had to be designed around: a CORS-mode request rejects
*identically* whether Sentinel is stopped or merely running a build without the
route. So a rejection falls back to the old opaque probe, which proves exactly
one thing — something is listening. That is the honest line between DISCONNECTED
and UNREACHABLE, and it is why the opaque fetch is still in the file.

States, all reached in a browser:

| Header | Panel | Note |
|---|---|---|
| `connected` | CONNECTED | "Sentinel is reading this digest. Its last reading is N old." |
| `degraded` | DISCONNECTED | wired, but says why the read failed |
| `unknown` | DISCONNECTED | wired, has not read yet — never mistaken for "looked and it was fine" |
| no route, host up | DISCONNECTED | "running but is not exposing the world-state probe" |
| nothing listening | UNREACHABLE | names the origin and the failure |

## Verification run

```
Aetherwatch  tests/test_{digest,intelligence,replay,research_api,workstation}.py   5/5 PASS
Sentinel     venv/Scripts/python.exe -m pytest                                     283 passed
             (261 before; +22 in test_world_state.py)
             ruff check backend/ tests/                                            clean
             mypy                                                                  clean, 24 files
Colour       grep -rE "#[0-9a-fA-F]{3,6}" worldmonitor/web/command/                no matches
```

Round trip, against live services:

- `curl 127.0.0.1:8788/api/digest` → **1,179 chars of `text`** intact, posture 54.2 HIGH.
- `tools.execute('world_state', {})` → 1,304 chars, under `RESULT_CAP` 3,000, ending
  *"Age of this reading: 26 hours old. This is the last state Aetherwatch collected,
  not the current one. Say so if you use it."*
- Aetherwatch stopped → tool returns
  *"Error: Aetherwatch unreachable at http://127.0.0.1:8788/api/digest … Say the
  world state is unavailable; do not answer from memory."*, and the probe state
  drops to `degraded` with **`posture: None`** — the previous reading is not
  carried forward, because a stale number held behind a failed refresh is how a
  disconnection comes to read as calm.
- Cross-origin fetch from `http://127.0.0.1:8788/command/` to the probe route in
  Chrome: header readable, panel renders CONNECTED, console clean on a full reload.

Degraded modes (plan Verification 8) hold in both directions: `/command` stayed
fully functional with Sentinel absent, and the Sentinel suite passes with
Aetherwatch stopped.

## Outstanding

- **WebView2 unverified.** Everything above was measured in Chrome. The probe
  route and the poller are backend work and are unaffected, but nothing here has
  run inside the pywebview window.
- **`aetherwatch.url` config key not added.** `world_state.base_url()` reads it
  if present, falls back to `AETHERWATCH_URL`, then to the default — so the key
  can land later with no change to that file. It was left out deliberately to
  keep off `backend/config.py` while Stage C was editing it. Adding it means one
  entry in `DEFAULTS` plus a row in `docs/CONFIGURATION.md`, which that repo's
  own test suite enforces.
- **Aetherwatch's build-time-only staleness warning** (correction 2 above) is
  still open on this side.
- **Not started:** Stage D (real geography) and Stage F (prototype cleanup).
