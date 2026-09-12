# Stage C — Sentinel avatar implementation

Applied 2026-09-12 in `C:/Users/sharo/local-ai-chat`.

The approved plan defines Stage C as the launch sequence and persistent avatar
using Sentinel's existing reactor and Python voice path. The Sentinel working
tree was clean before application. Writes outside the world-monitor workspace
were approved through the filesystem escalation tool.

## Implemented

- The owner's portrait, cropped `(0, 0, 1145, 880)` from `AVATAR/AVATAR_2.png`
  and preserved as transparent PNG, is the avatar on Home and in the arrival.
  Code owns only the light around her: an ambient halo and a floor glow. Her
  render already carries its own arcs and forehead point, so nothing is drawn
  over her.
- The crop ends at the collarbone, so a gradient mask fades her into the ground
  instead of ending on a rectangle edge.
- Two drawn rings sit on top, concentric with the arcs her render already
  carries. Their centre and radii are measured from the render, not guessed:
  its arcs are concentric on `(572, 512)` with an outer radius near 510, so the
  drawn pair nest just outside at 532 and 556. They are clipped to her box and
  feathered top and bottom.
- The launch ends with the shell assembling around her - topbar, heading, cards,
  composer and status bar staggering in while the rings sweep once. It runs only
  when the arrival finishes naturally, and never under reduced motion.
- Idle, working, speaking and wake-word listening read as changes in that light,
  never as a redrawn face. These are request states, not a waveform. The compact
  header reactor persists during conversation and carries the same labels.
- First arrival lasts 3.5 seconds on an opaque ground, skips on any key or click,
  restores input focus, and is bypassed on returning visits and under reduced
  motion.
- Greeting is dispatched through existing `/api/tts` after natural arrival
  completion, only with the saved voice toggle enabled. Skipping does not queue
  a greeting. Existing proactive greeting behavior remains independent.
- A missing portrait file degrades to the halo rather than a broken-image icon.
- The asset ships to Sentinel as WebP at 370 KB, encoded `exact` because her
  alpha is load-bearing. A PNG was 1.78 MB and tripped Sentinel's 500 KB
  large-file hook. The lossless master stays here as `AVATAR/AVATAR_2.png`.
- Mirrored shared tokens and legacy CSS aliases. Existing backend and microphone
  capture paths remain unchanged. Changelog and architecture table updated.

## Corrections made after the first pass

The first implementation staged the portrait into the repository and then never
referenced it. In its place `buildPortrait()` synthesized a face in SVG — an
ellipse head, ellipse eyes with dot pupils, a curve for a mouth, a path for hair
— inside a box whose `aspect-ratio: 1145 / 880` had been reserved for the photo
that never loaded. Its added arc rings used a `transform-origin` outside the
viewBox and orbited empty space. The owner reported the result as poor visual
design. Every synthesized-face path has since been removed; `grep` for the
`avatar-*` and `portrait-arcs` classes returns nothing.

The arrival overlay also faded in as a whole over an already-painted Home, so
for 700ms two portraits and two headings crossfaded through each other. The
ground is now opaque from the first frame and only its contents fade up.

## Verification

- Sentinel test suite: **261 passed** (`venv/Scripts/python.exe -m pytest`).
  The venv is at `venv/`, not `.venv/`, and runs Python 3.12.10; an earlier note
  claiming its interpreter was missing was wrong.
- Chrome inspection of the real frontend over a static server: the portrait
  loads at its native 1145x880, `portrait-unavailable` does not trigger, the
  presence label syncs to `Idle`, and the arrival opens on an opaque ground.
  Measured layout at a 1920x889 viewport: portrait 578x444, empty state 683px
  inside a 737px main area, no overflow. The only console errors are the static
  server answering `/api/*` with HTML, which is expected without a backend.
- Home sizing is `min(640px, 72vw, calc(50vh * 1.3011))`, so the heading, the
  line beneath it and the three cards stay on screen without a breakpoint jump.

## Stage C scope against the plan

The plan's Stage C asks for the launch sequence, a persistent presence on the
existing reactor, drawn rings over a still face, and voice through the existing
backend path. All four are now implemented. ADR-0005's caveat is satisfied:
`grep` finds no `getUserMedia` or `mediaDevices` in the frontend, and
`proactive.js` only reflects wake-word state the backend owns.

Measured in Chrome, each state settling and returning to idle:

| State | Outer ring | Inner ring | Colour |
|---|---|---|---|
| Idle | opacity .30, 96s drift | .22, 64s reverse | `--accent-hi` |
| Working | .62, 14s | .44, 9s | `--accent-hi` |
| Speaking | .44 | breathes at 1.1s | `--accent-hi` |
| Listening | .48 | .48 | `--live` |

Skip-by-click leaves focus in the composer, queues no greeting and runs no
assemble. The assembling flag clears itself and leaves no inline state behind.

## Outstanding

- WebView2 and actual microphone/speaker operation remain unverified; the
  browser inventory exposes Chrome, with no native app surface through cua.
- Live TTS, wake-word and end-to-end voice failure checks have not been run.
- Stages D–F were not started. The graphify development-tooling prerequisite
  remains unfulfilled; no graphify adoption is claimed.
