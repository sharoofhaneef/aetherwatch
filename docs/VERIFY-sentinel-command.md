# Sentinel command — Stage B verification

Verified 2026-09-12 on `feature/sentinel-command`, from baseline `26951a5`.

Implemented `worldmonitor/web/command/app.js` and `style.css`. The existing HTML,
tokens, API and older surfaces were preserved. `pyproject.toml` additionally includes
the command/shared assets in package data, as required by the interface plan's
installed-package acceptance criterion.

## Authority and scope

- The approved Sentinel plan takes precedence over the older unification plan:
  ambient globe motion is allowed, and Research has a subject selector above its views.
- The supplied Stage B direction and the user's instruction to execute it authorize
  this additive implementation and specimen; no additional design approval was inferred.
- The handoff's two implementation files were supplemented by the package-data fix
  and this verification record. No earlier surface was changed.
- Stages C–F remain outside this implementation. The previously completed digest
  route is consumed and checked, not rewritten.

## Executed checks

The five scripts were executed directly with `PYTHONPATH=.` using `.venv/Scripts/python.exe`.
These are excerpts of their real output; full output was displayed during execution.

```text
test_digest.py
all checks passed
PASS overflow stays within cap
PASS overflow explicitly withholds measurements
PASS overflow points to full qualifications
PASS overflow does not quote unqualified posture
PASS structured warnings untouched

test_intelligence.py
Ran 28 tests in 4.483s
OK

test_replay.py
all checks passed

test_research_api.py
Ran 6 tests in 0.528s
OK

test_workstation.py
PASS case API available
PASS workstation packaged locally
PASS legacy research remains available
PASS bad search bounds rejected
PASS cross-origin mutation rejected
PASS delivery cannot be forged through analyst API
PASS read-only consumer cannot acknowledge
```

The scripts completed successfully. The existing Starlette/httpx deprecation warning
was emitted; no dependencies were changed.

```text
rg -n '#[0-9a-fA-F]{3,6}' worldmonitor/web/command/
(no matches)

JavaScript syntax: PASS
command: 200
1179 chars of text
media: 200
PASS package patterns include all four command/shared assets
```

`node` was unavailable on the shell PATH; syntax and isolated JavaScript checks used
the available Node REPL and `vm.Script` instead. The local server was started with
`python -m uvicorn worldmonitor.api:app --host 127.0.0.1 --port 8788`.

Additional isolated JavaScript checks passed: fresh/thin/stale/empty classification,
future timestamp rejection, null measurement handling, text escaping, unsafe URL
rejection, category-token injection rejection, hemisphere clipping, failed HTTP status,
opaque versus acknowledged versus rejected presence probes, thumbnail 404 fallback,
AbortController timeout, and reduced-motion suppression of ambient rotation.
These tests used transient fixtures; the stored snapshot was not modified.

## Eight browser checks

| Check | Result | Evidence |
|---|---|---|
| 1. Relative posture and disclosures | PASS | 54.2 / HIGH · RELATIVE; full caveat and 40% hand-set prior visible. |
| 2. Trends | PASS | Africa +41.2; South America and Central Asia say “no comparison”. |
| 3. Evidence and thumbnails | PASS | Real headlines; loaded Guardian image with GUARDIAN-WORLD attribution; CBC, SCMP and Al Jazeera explicitly lack cached images. |
| 4. Escalation | PASS | “INSUFFICIENT: 0 of 11 regions scored.” |
| 5. Forecast skill | PASS | −0.012 with “Worse than a naive mean” and the uncalibrated-method qualification. |
| 6. Data states and weakness | PASS | Four labelled specimen modes, green fresh boundary, double amber stale boundary, dashed amber thin boundary, dashed empty panels; data withheld. Both weak signals remain visible with measurement opacity 0.6. |
| 7. Stale motion | PASS | The retained snapshot was over six hours old. No arrival/changed animation elements; only ambient globe rotation. Stale classification was also deliberately exercised in an isolated fixture. |
| 8. Console and requests | PASS with expected probe limitation | Browser console error/warning query returned `[]`; command, API, geometry and cached media loaded. The real Sentinel probe rejected and rendered UNREACHABLE; this expected failed probe cannot be eliminated while testing an absent host. |

Overview and Cases were visually inspected at 400px; Overview and Signals at 1440px.
Measured document scroll widths were 385px and 1425px respectively (scrollbar excluded),
so neither viewport had horizontal body overflow. Sources retains its 11 trust columns
in a horizontally scrollable table. All 12 sources and 50 cases rendered; the first
case displayed two evidence rows and two sources. Hash navigation and browser Back
returned to the expected view. Flat projection plotted all 500 coordinate-bearing
positions; globe projection clips the back hemisphere. Keyboard zoom changed globe radius.

## Limitations and deferred verification

- The snapshot does not supply contract prices. The market panel explicitly reports
  unavailable probabilities rather than substituting severity scores or inventing prices.
- Cross-origin opaque success proves only reachability. CONNECTED requires a readable,
  explicit integration acknowledgement; no such live acknowledgement was available.
  The three branches were checked in isolation. No Sentinel integration is claimed.
- A real cached thumbnail loaded; the 404 fallback was verified with an isolated
  failed-response fixture rather than altering the publisher cache.
- Reduced motion was checked in isolated JavaScript plus the existing global CSS rule,
  not by changing the user's OS preference.
- A wheel build could not run: `.venv` raises `ModuleNotFoundError: No module named
  'setuptools'`. Asset inclusion patterns were verified, but clean installation remains
  unverified.
- WebView2 rendering was not verified. The new surface uses solid panel backgrounds
  and does not depend on `backdrop-filter`; Chrome verification cannot substitute for
  a WebView2 run. Avatar/voice verification belongs to Stage C.
- Asking Sentinel a world question, measuring its token budget, and checking continued
  chat after stopping Aetherwatch require Stage E wiring in the other repository.
- The approved plan's earlier graphify development-tooling prerequisite was not
  retroactively installed in this Stage B continuation.

No Stage C–F implementation or cleanup was performed.
