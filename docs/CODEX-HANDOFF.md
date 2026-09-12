# Codex handoff

This file is maintained for Codex work only. It is a coordination record for
the project owner and Claude Code; it is separate from the product plans and
build logs.

## 2026-09-12 — review after model switch

### Previous Codex session

The last project session available in the local Codex session history was
`Build AETHERWATCH workstation`, ending around 2026-09-12 00:47 UTC. It
implemented and verified the evidence workstation, migrated the real corpus,
ran one live GDELT collection, and recorded these known limits:

- Browser interaction validation was not completed because no browser was
  connected.
- Sentinel consumption was not validated.
- Existing historical rows did not receive invented actor codes; dyad
  analytics covered newly ingested coded events.
- No source activation, remote exposure, or default UI switch was made.

### Changes since that session

The current branch is `feature/evidence-workstation` at commit
`63b4b5a` (`docs: plan the unification of five front ends into one
application`). Git history shows these follow-up changes:

1. Workstation records now use arrival order as a deterministic tie-breaker,
   fixing nondeterministic results when records share a timestamp.
2. The GDELT collector now tolerates the short publishing race between
   `lastupdate.txt` and the newest ZIP, with bounded fallback and a visible
   warning. Other failures remain errors.
3. `docs/PLAN-UNIFICATION.md` documents the current five-surface architecture,
   the wiring and vocabulary problems, and the staged path toward one
   application shell.

The working tree was clean before this handoff was added.

### Current verification

Using `.venv\Scripts\python.exe` (Python 3.12.10), with the repository on
`PYTHONPATH`, all committed direct test scripts passed:

- `tests/test_digest.py`
- `tests/test_intelligence.py`
- `tests/test_replay.py`
- `tests/test_research_api.py`
- `tests/test_workstation.py`

The environment does not provide the `pytest` module, so `python -m pytest`
cannot be used. FastAPI tests pass with the existing Starlette/httpx
deprecation warning.

### Review boundary

This comparison is based on the local Codex session history, Git history, the
repository documentation, and the current test run. It does not imply that
the last session's browser or Sentinel gates have since been completed.

### Coordination rule

Claude Code may continue to use the existing product plans and build logs.
Codex should append project handoffs and review findings here rather than
rewriting Claude-facing planning documents unless the user explicitly asks
for that document to be updated.

## 2026-09-12 — Stage 0 homepage concept exploration

Produced five built-in image_gen desktop studies in `docs/homepage-concepts/`:
Change Receipt, Watchfloor, Open Dossier, Comparison Board, and Watch / Investigate.
`index.html` is a local comparison gallery; README records equal motivations,
tradeoffs, interaction assumptions and data boundaries; prompts.json preserves
generation prompts. Supplied owner snapshot values were used, not re-labelled
as current live data. System Segoe UI / Consolas assumed; no font download.

Visually inspected all five renders. Corrected generator-added case HIGH badges,
dimmed weak signals, and removed imprecise comparison bars. Map studies remain
schematic; production must use packaged geography and actual coordinates.
Generated type and border colours remain illustrative, not pixel-exact CSS specs.
Change Receipt explicitly shows first visit; browser-local comparison state is
proposed, not implemented. No application code or Claude-facing plans changed.
Stage 0 remains not started in the plan, pending owner direction approval.
No application tests run for these design-only artifacts. Existing untracked
design canvases and this handoff were preserved. Branch observed at cf2b4d8.

### Owner feedback — new visual direction

Owner rejected all five concepts and explicitly authorized a new theme/palette.
Rendered `homepage-concepts/06-horizon.webp` with built-in image_gen; exact prompt
is in `06-horizon-prompt.txt`. Horizon uses warm charcoal, ivory, chartreuse and
terracotta, editorial serif typography and a cropped schematic globe. Visually
reviewed supplied values and uncertainty text. Tradeoff: large typography and
geographic atmosphere reduce above-fold density. System Georgia / Segoe UI /
Consolas assumed; generated font rendering is illustrative. No implementation
or approval recorded; earlier palette constraint superseded by owner permission.

### Operations environment — local interactive concept

Owner clarified that the desired design should feel like a fictional private
organisation's OS, with functionality, and then explicitly requested avoiding
imagegen after generation failures. Built `homepage-concepts/operations-console.html`
as an inline interactive design study and `operations-console-preview.html` as
a standalone desktop preview. Both are self-contained, using packaged coastline
geometry, system fonts and supplied frozen snapshot values. No network assets,
build toolchain or application integration was added.

Interactions: globe drag/keyboard rotation, flat projection, supplied-coordinate
inspection, evidence search, queue tabs, Monitor/Atlas/Cases/Daily/Sources views,
case/provenance details, density and inspector toggles. Counts and gaps remain
explicit. Cases/Daily/Sources are bounded concept views, not new live features.
The preview does not implement viewer checkpoints, URL state or native OS chrome.

Static markup/geometry checks completed via check_console.py. Browser visual and
interaction verification was unavailable: cua inventory returned no browsers/apps.
Owner approval remains pending; production files and Stage 0 table unchanged.

## 2026-09-12 — Obsidian observatory refinement

Updated the API-backed `/preview/` interface following owner feedback on palette,
typography, functional globe theatrics and evidence connections. Added obsidian,
ivory and copper styling, display serif headings and instrument typography;
opt-in regional scan cycles the globe and evidence inspector every 4.5 seconds.
Source-by-region matrix covers the returned record page, with selectable cells
and linked record inspection. Relationships are explicitly shared metadata,
not causal claims. Search now preserves publisher image URLs from RSS raw data;
the inspector displays attributed images with unavailable/error states.
No synthetic evidence imagery or inferred relationship lines were added.

Validation: six research/API tests pass, including image provenance and absent
image behavior; git diff whitespace check passes. Browser inventory returned no
connected apps or browsers, so visual and browser interaction QA remain pending.
The local environment also has no discovered Node executable for JS syntax QA.
Existing untracked design concepts were preserved.

### Connected browser verification

Chrome connected and local preview started on http://localhost:8788/preview/.
Verified desktop rendering, region scan state changes, matrix cell drill-down
and record inspection, an actual publisher image with attribution, projection
switching and narrow layout (390px override; 375px content width, no horizontal
page overflow). Fixed matrix symbols damaged by shell encoding; increased
wide-screen globe height and instrument label sizes. No captured console errors.
Browser viewport restored and preview tab retained for owner review.
