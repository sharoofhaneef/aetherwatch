'use strict';

const $ = id => document.getElementById(id);
const shell = $('shell');
const finite = value => typeof value === 'number' && Number.isFinite(value);
const rows = value => Array.isArray(value) ? value : [];
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));
const fmt = (value, digits = 1) => finite(value) ? value.toLocaleString('en-GB', {
  maximumFractionDigits: digits, minimumFractionDigits: digits
}) : 'unavailable';
const num = (value, digits = 1) => `<span class="${finite(value) ? 'num' : 'unavailable'}">${fmt(value, digits)}</span>`;
const human = value => String(value ?? 'unavailable').replaceAll('_', ' ');
const stamp = value => finite(value) ? new Date(value * 1000).toISOString().replace('T', ' ').slice(0, 19) + ' UTC' : 'unavailable';
const categories = ['conflict', 'headline', 'seismic', 'storm', 'flood', 'wildfire',
  'volcano', 'diplomacy', 'cooperation', 'space', 'orbital', 'market', 'other'];
const categoryToken = category => '--cat-' + (categories.includes(category) ? category :
  category === 'space_weather' ? 'space' : 'other');
let snapshot = null;
let health = null;
let cases = null;
let sources = null;
let forcedState = '';
let snapshotError = 'Snapshot has not loaded.';
let healthError = 'Health totals have not loaded.';
let casesError = 'Cases have not loaded.';
let sourcesError = 'Source registry has not loaded.';
let previousCards = new Set();
let renderedSnapshot = null;
let renderedFeed = '';
let coastlines = [];
let coastError = '';
let points = [];
let selectedUid = '';
let evidenceToken = 0;
let projection = 'globe';
let longitude = 15;
let latitude = 12;
let zoom = 1;
let targetZoom = 1;
let drag = null;
let velocity = 0;
let lastInteraction = 0;
let lastFrame = 0;
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

function safeURL(value) {
  try {
    const url = new URL(value);
    return ['http:', 'https:'].includes(url.protocol) ? url.href : null;
  } catch { return null; }
}

function link(title, url) {
  const valid = safeURL(url);
  return valid ? `<a href="${esc(valid)}" target="_blank" rel="noopener noreferrer">${esc(title)}</a>` : esc(title);
}

const SENTINEL_ORIGIN = 'http://127.0.0.1:8743';

async function request(url, kind = 'json', options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(url, { cache: 'no-store', ...options, signal: controller.signal });
    if (kind === 'probe') return response;
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response[kind]();
  } catch (error) {
    throw new Error(error.name === 'AbortError' ? 'request timed out after 8 seconds' : error.message);
  } finally { clearTimeout(timeout); }
}

function setText(id, value, animate = false) {
  const node = $(id);
  const text = String(value ?? 'Unavailable');
  const changed = node.textContent !== text;
  node.textContent = text;
  if (changed && animate && shell.dataset.state === 'fresh' && !forcedState && !reducedMotion.matches) {
    node.classList.remove('changed');
    void node.offsetWidth;
    node.classList.add('changed');
  }
}

function unavailable(id, message) {
  $(id).innerHTML = `<li class="note">${esc(message)}</li>`;
}

function snapshotTime() {
  if (finite(snapshot?.generated_at)) return snapshot.generated_at * 1000;
  return Date.parse(snapshot?.generated_at);
}

function dataState() {
  if (!snapshot) return 'empty';
  const time = snapshotTime();
  // Staleness takes precedence; coverage remains disclosed in the banner and panels.
  if (!Number.isFinite(time) || Date.now() - time >= 1200000 || time > Date.now() + 60000) return 'stale';
  const coverage = snapshot.coverage ?? {};
  if (!finite(snapshot.posture?.baseline_maturity) || snapshot.posture.baseline_maturity < .6 ||
      !finite(coverage.buckets_populated) || !finite(coverage.buckets_in_window) ||
      coverage.buckets_populated < coverage.buckets_in_window) return 'thin';
  return 'fresh';
}

function updateFreshness() {
  const actual = dataState();
  shell.dataset.state = forcedState || actual;
  shell.dataset.review = forcedState ? 'true' : 'false';
  const age = Date.now() - snapshotTime();
  setText('snapshot-age', snapshot && Number.isFinite(age) ?
    age < 0 ? 'clock ahead' : `${Math.floor(age / 60000)}m` : 'unknown age');
  setText('snapshot-state', (forcedState ? `${forcedState} · REVIEW` : actual).toUpperCase());
  const explanations = {
    fresh: 'Snapshot is within 20 minutes and its baseline and bucket coverage are sufficient.',
    stale: 'Snapshot is not current. These are retained readings, not live conditions.',
    thin: 'Thin data — measurements are dimmed, not hidden. Baseline or collection coverage is incomplete.',
    empty: 'Snapshot unavailable. Missing evidence cannot establish calm conditions. ' + snapshotError
  };
  const coverage = snapshot?.coverage;
  const gaps = coverage && finite(coverage.buckets_populated) && finite(coverage.buckets_in_window) ?
    ` Coverage: ${coverage.buckets_populated} of ${coverage.buckets_in_window} buckets populated.` : '';
  $('state-banner').textContent = forcedState ?
    `SPECIMEN REVIEW: ${forcedState.toUpperCase()}. Real data withheld. Actual snapshot state: ${actual}. Reviewing the ${forcedState} presentation; no readings are asserted.` : explanations[actual] + gaps;
}

function renderSnapshot() {
  updateFreshness();
  const doc = forcedState ? null : snapshot;
  const missing = forcedState ? 'Data withheld for specimen review; no sample readings invented.' : snapshotError;
  $('posture-index').classList.toggle('missing-value', !doc || !finite(doc.posture?.index));
  if (!doc) {
    ['posture-index', 'posture-level', 'posture-method', 'posture-prior', 'globe-count', 'coverage-sub', 'forecast-skill'].forEach(id => setText(id, 'Unavailable'));
    setText('posture-caveat', missing);
    setText('regions-note', 'Missing regional evidence is not an all-clear.');
    ['regions', 'drivers', 'feed', 'markets', 'collectors', 'anomalies', 'forecasts'].forEach(id => unavailable(id, missing));
    setText('escalation', 'Escalation unavailable. ' + missing);
    setText('state-grid', missing);
    $('dial-arc').style.strokeDashoffset = '302';
    setText('dial-label', 'Posture index unavailable');
    points = [];
    clearSelection();
    renderedFeed = '';
    updateGlobeContent(missing);
    return;
  }
  const posture = doc.posture ?? {};
  setText('posture-index', fmt(posture.index), renderedSnapshot !== null);
  setText('posture-level', posture.level ? `${posture.level} · RELATIVE` : 'Band unavailable');
  setText('posture-method', posture.method);
  setText('posture-caveat', posture.caveat || 'Relative dial for this installation, not an absolute danger measure.');
  setText('posture-prior', finite(posture.prior_weight) ? `${fmt(posture.prior_weight * 100, 0)}% of each regional score is a hand-set prior.` : 'Hand-set prior weight unavailable.');
  $('dial-label').textContent = `Relative posture index ${fmt(posture.index)}`;
  $('dial-arc').style.strokeDashoffset = String(finite(posture.index) ? 302 * (1 - Math.max(0, Math.min(100, posture.index)) / 100) : 302);
  $('regions').innerHTML = rows(doc.hotspots).map(region => {
    const comparison = region.trend_status === 'ok' && finite(region.trend_24h);
    const trend = comparison ? `<span class="num">${region.trend_24h > 0 ? '+' : ''}${fmt(region.trend_24h)}</span>` : 'no comparison';
    return `<li><div class="row"><span>${esc(human(region.label || region.region))}</span>${num(region.combined)}</div>
      <div class="row secondary"><span class="band">${esc(region.band)}</span><span>${trend}</span></div></li>`;
  }).join('') || '<li class="note">Regional comparisons unavailable.</li>';
  setText('regions-note', 'Bands are relative to this installation. Trends require a supported comparison.');
  $('drivers').innerHTML = rows(posture.drivers).map(item => `<li><div>${esc(human(item.region))} · ${esc(human(item.category))}</div>
    <div class="secondary">Deviation ${num(item.z, 2)} σ · severity ${num(item.severity, 2)}</div></li>`).join('') || '<li>No contributors supplied.</li>';
  renderFeed(rows(doc.briefing?.cards));
  // The snapshot does not publish contract prices. A severity score cannot substitute for one.
  unavailable('markets', 'Contract prices are not supplied by this snapshot. Traded probabilities are unavailable.');
  const coverage = doc.coverage ?? {};
  setText('coverage-sub', `${rows(coverage.collectors).length} sources · ${fmt(coverage.buckets_populated, 0)} / ${fmt(coverage.buckets_in_window, 0)} buckets`);
  $('collectors').innerHTML = rows(coverage.collectors).map(item => {
    const cadence = rows(sources?.items).find(source => source.id === item.name)?.cadence_s;
    const old = finite(item.last_ok) && Date.now() / 1000 - item.last_ok > (finite(cadence) ? cadence * 3 : 1200);
    const state = item.last_error ? 'error' : !finite(item.last_ok) || old || item.last_ok < item.last_run ? 'degraded' : '';
    return `<li class="${state}"><strong>${esc(human(item.name))}</strong><div>${state || 'last attempt succeeded'}</div>
      <div>Last count ${num(item.last_count, 0)}</div><div>Retained ${num(health?.by_source?.[item.name], 0)}</div>
      <div class="secondary">Attempt ${esc(stamp(item.last_run))}<br>Success ${esc(stamp(item.last_ok))}</div>
      ${item.last_error ? `<div>${esc(item.last_error)}</div>` : ''}</li>`;
  }).join('') || '<li>Source run history unavailable.</li>';
  $('state-grid').innerHTML = `<div><span class="label">RETAINED EVIDENCE</span>${num(health?.events, 0)}<p class="note">${esc(health ? 'Current database total; separate from snapshot time.' : healthError)}</p></div>
    <div><span class="label">BASELINE MATURITY</span>${num(finite(posture.baseline_maturity) ? posture.baseline_maturity * 100 : null, 0)}<p class="note">Percent of baseline maturity, not confidence in world conditions.</p></div>
    <div><span class="label">ESCALATION COVERAGE</span><p class="degraded">${doc.escalation?.coverage?.regions_scored === 0 ? 'Insufficient' : 'See Signals for scoring limits'}</p></div>
    <div><span class="label">GENERATED AT</span><p>${esc(stamp(doc.generated_at))}</p></div>`;
  renderSignals(doc);
  points = rows(doc.map_points).filter(point => finite(point.lat) && finite(point.lon) && Math.abs(point.lat) <= 90 && Math.abs(point.lon) <= 180);
  // A selection cannot survive a snapshot that no longer plots it.
  if (selectedUid && !points.some(point => point.uid === selectedUid)) clearSelection();
  updateGlobeContent();
  renderedSnapshot = doc.generated_at;
}

function renderFeed(cards) {
  const signature = JSON.stringify(cards);
  if (signature === renderedFeed) return;
  renderedFeed = signature;
  const kinds = { verdict: 'assessment', anomaly: 'signal', ground_truth: 'evidence', headline: 'evidence', limits: 'limits' };
  const newPublication = renderedSnapshot !== null && renderedSnapshot !== snapshot.generated_at;
  const keys = cards.map(card => JSON.stringify([card.kind, card.headline, card.url, card.body]));
  $('feed').innerHTML = cards.map((card, index) => {
    const arrival = newPublication && !previousCards.has(keys[index]) && dataState() === 'fresh';
    const certainty = ['OBSERVED', 'MEASURED', 'PROVISIONAL'].includes(card.certainty) ? card.certainty : 'UNAVAILABLE';
    const photo = card.kind === 'headline' || card.media_key;
    return `<li${arrival ? ' class="arrival"' : ''}><div class="row"><span class="chip" data-chip="${certainty.toLowerCase()}">${certainty}</span>
      <span class="label">${kinds[card.kind] || 'assessment'}</span></div><h3>${link(card.headline, card.url)}</h3>
      ${photo ? `<figure data-media="${index}"><div class="media-missing">Image unavailable — ${card.media_key ? 'loading cached publisher image' : 'no cached publisher image'}</div><figcaption>${esc(card.outlet || 'Publisher attribution unavailable')}</figcaption></figure>` : ''}
      ${rows(card.body).map(body => `<p>${esc(body)}</p>`).join('')}</li>`;
  }).join('') || '<li class="note">No assessments or evidence supplied by the snapshot.</li>';
  previousCards = new Set(keys);
  cards.forEach((card, index) => {
    if (/^[0-9a-f]{16}$/.test(card.media_key || '')) loadMedia(card, index);
  });
}

async function loadMedia(card, index) {
  const figure = $('feed').querySelector(`[data-media="${index}"]`);
  if (!figure) return;
  try {
    const blob = await request(`/media/${card.media_key}`, 'blob');
    if (!figure.isConnected) return;
    const image = document.createElement('img');
    image.alt = `Publisher image accompanying: ${card.headline || 'evidence'}`;
    const url = URL.createObjectURL(blob);
    image.onload = () => URL.revokeObjectURL(url);
    image.onerror = () => {
      URL.revokeObjectURL(url);
      const missing = document.createElement('div');
      missing.className = 'media-missing';
      missing.textContent = 'Image unavailable — cached image could not be decoded.';
      image.replaceWith(missing);
    };
    image.src = url;
    figure.firstElementChild.replaceWith(image);
  } catch (error) {
    if (figure.isConnected) figure.firstElementChild.textContent = `Image unavailable — ${error.message}.`;
  }
}

function renderSignals(doc) {
  $('anomalies').innerHTML = rows(doc.anomalies).map(item => `<li class="${item.weak ? 'weak' : ''}">
    <div class="row"><strong>${esc(human(item.region))} · ${esc(human(item.category))}</strong><span class="chip">${item.weak ? 'THIN BASELINE' : 'MEASURED'}</span></div>
    <p>Deviation ${num(item.z, 2)} σ · ${esc(item.direction === 'spike' ? 'increase' : human(item.direction))}</p>
    <p>Current ${num(item.current, 0)} · baseline mean ${num(item.baseline_mean, 3)} · samples ${num(item.samples, 0)}</p>
    <p class="note">Baseline confidence ${num(item.baseline_confidence, 3)}. ${esc(item.note)}</p></li>`).join('') || '<li class="note">No measured deviations supplied; this does not establish calm conditions.</li>';
  const escalation = doc.escalation;
  const coverage = escalation?.coverage;
  $('escalation').innerHTML = coverage ? `<p class="${coverage.regions_scored === 0 ? 'degraded' : ''}">${coverage.regions_scored === 0 ? 'INSUFFICIENT' : 'Scoring coverage'}: ${num(coverage.regions_scored, 0)} of ${num(coverage.regions_seen, 0)} regions scored.</p>
    ${rows(escalation.regions).map(item => `<p class="note">${esc(human(item.region))} — ${esc(human(item.status))}. ${esc(item.note)} ${esc(item.gdelt_attention_note)}</p>`).join('')}` : 'Escalation coverage unavailable.';
  const forecasts = rows(doc.forecasts);
  const global = forecasts.find(item => item.region === 'GLOBAL' && item.category === 'headline');
  const skill = global?.backtest?.skill_vs_naive;
  $('forecast-skill').innerHTML = `Global headline backtest skill versus naive mean: ${num(skill, 3)}. ${finite(skill) ? skill < 0 ? 'Worse than a naive mean.' : 'Historical backtest only.' : 'Backtest unavailable.'} These are experimental arrival-rate expectations, not calibrated forecasts.`;
  $('forecasts').innerHTML = forecasts.map(item => `<li><strong>${esc(human(item.region))} · ${esc(human(item.category))}</strong>
    <p>Expected ${num(item.expected)} · interval ${rows(item.interval).map(value => num(value, 2)).join(' – ') || 'unavailable'} · ${esc(human(item.direction))}</p>
    <p class="note">Confidence ${num(item.confidence, 3)} · backtest skill ${num(item.backtest?.skill_vs_naive, 3)}. Confidence describes the method, not a calibrated probability.</p></li>`).join('') || '<li class="note">Arrival-rate expectations unavailable.</li>';
}

function renderCases() {
  if (forcedState || !cases) {
    setText('cases-sub', 'grouped evidence unavailable');
    return unavailable('cases', forcedState ? 'Case evidence withheld for specimen review.' : casesError);
  }
  setText('cases-sub', `${rows(cases.items).length} cases shown · grouped evidence`);
  $('cases').innerHTML = rows(cases.items).map(item => `<li><h3>${esc(item.title || item.headline || 'Untitled case')}</h3>
    <p class="secondary">${esc(human(item.region))} · ${esc(human(item.category))}</p>
    <p>Evidence ${num(item.reports, 0)} · sources ${num(item.publishers, 0)}</p>
    <p class="note">Case reference: ${esc(item.id)}. Grouping does not establish independent corroboration.</p></li>`).join('') || '<li>No cases returned. This is not an all-clear.</li>';
}

function renderSources() {
  const headers = ['Source', 'Status', 'Licence', 'Archive excerpts', 'Geography', 'Subject', 'Credentials', 'Cadence (seconds)', 'Last attempt', 'Latest source time', 'Error'];
  $('registry').innerHTML = `<thead><tr>${headers.map(label => `<th scope="col">${label}</th>`).join('')}</tr></thead><tbody>${forcedState || !sources ?
    `<tr><td colspan="11">${esc(forcedState ? 'Source evidence withheld for specimen review.' : sourcesError)}</td></tr>` :
    rows(sources.items).map(item => `<tr><td>${link(item.name || item.id, item.url)}</td><td class="${item.status === 'error' ? 'error' : ['stale', 'partial', 'never_collected'].includes(item.status) ? 'degraded' : ''}">${esc(human(item.status))}</td>
      <td>${esc(item.licence || 'Unknown')}</td><td>${item.archive_excerpt === true ? 'Permitted' : item.archive_excerpt === false ? 'Not permitted' : 'Unknown'}</td>
      <td>${esc(human(item.geography))}</td><td>${esc(human(item.subject))}</td><td>${esc(item.credentials ?? 'Unknown')}</td><td>${num(item.cadence_s, 0)}</td>
      <td>${esc(stamp(item.last_attempt))}</td><td>${esc(stamp(item.latest_source_time))}</td><td>${esc(item.error || 'No error reported')}</td></tr>`).join('') || '<tr><td colspan="11">No source definitions returned.</td></tr>'}</tbody>`;
}

async function probePresence() {
  // Sentinel answers /api/world/probe with the state its own poller measured,
  // and grants this origin permission to read the header. Probing its root, as
  // this did before the route existed, could only ever return an opaque
  // response - so the header was unreadable and the panel could never say more
  // than "reachable".
  //
  // The catch is that a CORS-mode request rejects identically whether Sentinel
  // is stopped or merely running a build without the route: no response reaches
  // us either way. So a rejection falls back to the opaque probe, which proves
  // exactly one thing - that something is listening - and that is the honest
  // difference between DISCONNECTED and UNREACHABLE.
  try {
    const response = await request(`${SENTINEL_ORIGIN}/api/world/probe`, 'probe', { credentials: 'omit' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const header = response.headers.get('X-Sentinel-World-State');
    const body = await response.json().catch(() => ({}));
    const connected = header === 'connected';
    $('presence').dataset.link = connected ? 'connected' : 'disconnected';
    setText('presence-state', connected ? 'CONNECTED' : 'DISCONNECTED');
    setText('presence-note', presenceNote(header, body));
  } catch (error) {
    await probeReachability(error);
  }
}

async function probeReachability(cause) {
  try {
    // Opaque success proves reachability only, never an established integration.
    await request(SENTINEL_ORIGIN, 'probe', { mode: 'no-cors', credentials: 'omit' });
    $('presence').dataset.link = 'disconnected';
    setText('presence-state', 'DISCONNECTED');
    setText('presence-note', 'Sentinel is running but is not exposing the world-state probe.');
  } catch (error) {
    $('presence').dataset.link = 'unreachable';
    setText('presence-state', 'UNREACHABLE');
    setText('presence-note', `Nothing is answering on ${SENTINEL_ORIGIN}: ${cause.message}.`);
  }
}

function presenceNote(header, body) {
  if (header === 'connected') {
    const age = typeof body.age_hours === 'number' ? ` Its last reading is ${humanHours(body.age_hours)} old.` : '';
    return `Sentinel is reading this digest.${age}`;
  }
  if (header === 'degraded') return `Sentinel is wired but cannot read the digest: ${body.detail || 'no detail given'}`;
  if (header === 'unknown') return 'Sentinel is wired but has not read the digest yet.';
  return 'Sentinel answered without a world-state header; integration not confirmed.';
}

function humanHours(hours) {
  if (hours < 1) return `${Math.max(Math.round(hours * 60), 1)} minutes`;
  if (hours < 48) return `${Math.round(hours)} hours`;
  return `${Math.round(hours / 24)} days`;
}


function updateGlobeContent(message = '') {
  setText('globe-count', snapshot && !forcedState ? `${points.length} coordinate-bearing positions` : 'positions unavailable');
  setText('map-coverage', coverageSentence());
  $('globe-empty').hidden = points.length > 0 && !coastError;
  setText('globe-empty', message || coastError || 'No coordinate-bearing evidence supplied. Geographic coverage is unavailable.');
  $('globe-legend').innerHTML = [...new Set(points.map(point => point.category))].sort().map(category =>
    `<li style="--point-color:var(${categoryToken(category)})"><i aria-hidden="true"></i>${esc(human(category))}</li>`).join('');
  drawGlobe();
}

function coverageSentence() {
  if (!snapshot || forcedState) return 'Plot coverage unavailable.';
  const coverage = snapshot.map_coverage;
  if (!coverage || !finite(coverage.window_hours)) {
    // An older snapshot cannot say what its plot layer covers. Saying so beats
    // stating a window this page assumed.
    return 'This snapshot does not state the window its plot layer covers.';
  }
  const window = `the last ${coverage.window_hours} hours`;
  // The cap is the part worth stating: a map showing 500 of a busy window's
  // rows, captioned as though it held them all, is a quiet overstatement.
  const capped = finite(coverage.eligible) && finite(coverage.cap) && coverage.eligible > coverage.cap
    ? ` Capped at ${coverage.cap} of ${coverage.eligible} eligible, keeping the most severe.`
    : '';
  return `Plotting ${coverage.plotted ?? points.length} coordinate-bearing records from ${window}.${capped}`
    + ' Records without a published coordinate are counted regionally and are not on this map.';
}

function project(lon, lat) {
  const radians = Math.PI / 180;
  const delta = ((lon - longitude + 540) % 360 - 180) * radians;
  if (projection === 'flat') return [360 + delta / Math.PI * 330 * zoom, 215 - lat / 90 * 190 * zoom, true];
  const phi = lat * radians;
  const centre = latitude * radians;
  const visible = Math.sin(centre) * Math.sin(phi) + Math.cos(centre) * Math.cos(phi) * Math.cos(delta) >= 0;
  return [360 + 192 * zoom * Math.cos(phi) * Math.sin(delta),
    215 - 192 * zoom * (Math.cos(centre) * Math.sin(phi) - Math.sin(centre) * Math.cos(phi) * Math.cos(delta)), visible];
}

function geoPath(ring) {
  let path = '';
  let previous = null;
  for (const coordinate of ring) {
    if (!Array.isArray(coordinate) || !finite(coordinate[0]) || !finite(coordinate[1])) continue;
    const point = project(coordinate[0], coordinate[1]);
    if (!point[2]) { previous = null; continue; }
    const connected = previous && Math.abs(point[0] - previous[0]) < 180 * zoom;
    path += `${connected ? 'L' : 'M'}${point[0].toFixed(1)},${point[1].toFixed(1)}`;
    previous = point;
  }
  return path;
}

function drawGlobe() {
  const grid = [];
  for (let lat = -60; lat <= 60; lat += 30) {
    grid.push(Array.from({ length: 181 }, (_, index) => [-180 + index * 2, lat]));
  }
  for (let lon = -180; lon < 180; lon += 30) {
    grid.push(Array.from({ length: 91 }, (_, index) => [lon, -90 + index * 2]));
  }
  $('globe').innerHTML = (projection === 'globe' ? `<circle class="ocean" cx="360" cy="215" r="${192 * zoom}"/>` : '<rect class="ocean" x="0" y="0" width="720" height="430"/>') +
    `<path class="graticule" d="${grid.map(geoPath).join('')}"/><path class="coast" d="${coastlines.map(geoPath).join('')}"/>` +
    points.map(point => {
      const position = project(point.lon, point.lat);
      if (!position[2]) return '';
      const chosen = point.uid && point.uid === selectedUid;
      return `<circle class="map-point${chosen ? ' selected' : ''}" style="--point-color:var(${categoryToken(point.category)})" cx="${position[0].toFixed(1)}" cy="${position[1].toFixed(1)}" r="${chosen ? 4 : 2}"${point.uid ? ` data-uid="${esc(point.uid)}"` : ''}><title>${esc(human(point.category))}: ${fmt(point.lat, 3)}, ${fmt(point.lon, 3)}</title></circle>`;
    }).join('');
}

// --- the selected position ---------------------------------------------------
//
// `map_points` carries a uid and nothing else of the record, so opening a point
// is a request rather than a lookup in memory. That is deliberate: inlining 500
// titles and urls would roughly triple the largest block in a document this page
// re-fetches every 60 seconds, to carry evidence for the one point somebody
// eventually clicks.

function clearSelection() {
  const had = selectedUid !== '';
  selectedUid = '';
  evidenceToken += 1;  // abandons an in-flight request rather than letting it land
  const panel = $('point-evidence');
  // renderSnapshot calls this on its no-data path, so a missing element here
  // would abort the whole render and take every other panel down with it. A
  // browser holding a cached index.html against a newer app.js is enough to
  // reach that, and one absent panel must not cost the surface.
  if (!panel) return;
  panel.dataset.state = 'idle';
  $('point-body').hidden = true;
  $('point-empty').hidden = false;
  setText('point-empty', 'No position selected. Choose a point to open the record behind it.');
  // Redraw here rather than at each call site: dropping the selection without
  // it leaves the highlight on the globe contradicting the empty panel.
  if (had) drawGlobe();
}

async function selectPoint(uid) {
  if (!points.some(candidate => candidate.uid === uid)) return;
  selectedUid = uid;
  drawGlobe();

  const panel = $('point-evidence');
  const body = $('point-body');
  // A sweep across the panel being queried, never a spinner over the page: the
  // rest of the surface is still showing real data and has not gone uncertain.
  panel.dataset.state = 'querying';
  body.hidden = true;
  $('point-empty').hidden = false;
  setText('point-empty', 'Opening the record behind this position…');

  const token = ++evidenceToken;
  try {
    const record = await request(`/api/event/${encodeURIComponent(uid)}`);
    if (token !== evidenceToken) return;  // a later selection already won
    renderEvidence(record);
  } catch (error) {
    if (token !== evidenceToken) return;
    panel.dataset.state = 'unavailable';
    body.hidden = true;
    $('point-empty').hidden = false;
    // 404 here is not a broken link: the position is plotted from the snapshot,
    // which can outlive the row in a corpus that ages out. Say that rather than
    // implying the evidence never existed.
    setText('point-empty', /HTTP 404/.test(error.message)
      ? 'This position is plotted from the current snapshot, but its record is no longer held in the corpus.'
      : `The record behind this position could not be opened: ${error.message}.`);
  }
}

function renderEvidence(record) {
  const panel = $('point-evidence');
  const body = $('point-body');
  const field = (label, value) => `<dt>${esc(label)}</dt><dd>${value}</dd>`;
  body.innerHTML =
    field('Report', link(record.title || 'Untitled report', record.url)) +
    field('Source', esc(human(record.source))) +
    field('Category', esc(human(record.category))) +
    field('Region', esc(human(record.region))) +
    field('Country', esc(record.country || 'not stated by the source')) +
    field('Reported position', `<span class="num">${fmt(record.lat, 4)}, ${fmt(record.lon, 4)}</span>`) +
    field('Severity', num(record.severity, 3)) +
    field('Event time', `<span class="num">${esc(stamp(record.ts))}</span>`);
  panel.dataset.state = 'loaded';
  $('point-empty').hidden = true;
  body.hidden = false;
}

function stepSelection(direction) {
  if (!points.length) return;
  const current = points.findIndex(point => point.uid === selectedUid);
  const next = (current + direction + points.length * 2) % points.length;
  const target = points[next];
  if (!target || !target.uid) return;
  // Bring it into view, otherwise stepping can select a point on the far side
  // of the globe and nothing visible changes.
  longitude = target.lon;
  latitude = Math.max(-80, Math.min(80, target.lat));
  lastInteraction = performance.now();
  velocity = 0;
  selectPoint(target.uid);
}

function animateGlobe(time) {
  const delta = Math.min(100, time - lastFrame || 16);
  lastFrame = time;
  if (!document.hidden && shell.dataset.view === 'overview') {
    let changed = false;
    if (!reducedMotion.matches && !drag && projection === 'globe') {
      longitude += velocity * delta / 16;
      velocity *= Math.pow(.94, delta / 16);
      if (time - lastInteraction > 3000) longitude += delta * .0012;
      changed = true;
    }
    if (Math.abs(zoom - targetZoom) > .001) {
      zoom = reducedMotion.matches ? targetZoom : zoom + (targetZoom - zoom) * .18;
      changed = true;
    }
    longitude = (longitude + 360) % 360;
    if (changed) drawGlobe();
  }
  requestAnimationFrame(animateGlobe);
}

function navigate() {
  const view = location.hash.slice(1);
  const active = ['overview', 'signals', 'cases', 'sources'].includes(view) ? view : 'overview';
  shell.dataset.view = active;
  document.querySelectorAll('.view').forEach(section => { section.hidden = section.dataset.view !== active; });
  document.querySelectorAll('[data-nav]').forEach(button => {
    if (button.dataset.nav === active) button.setAttribute('aria-current', 'true');
    else button.removeAttribute('aria-current');
  });
}

function setup() {
  const subject = document.createElement('div');
  subject.className = 'subject-bar';
  subject.innerHTML = '<label for="research-subject">RESEARCH / SUBJECT</label><select id="research-subject"><option value="world">World intelligence · Aetherwatch</option></select>';
  const banner = document.createElement('div');
  banner.id = 'state-banner';
  banner.className = 'state-banner';
  banner.setAttribute('role', 'status');
  $('workspace').prepend(subject, banner);
  $('workspace').tabIndex = -1;
  $('feed').tabIndex = 0;
  $('feed').setAttribute('aria-label', 'Assessments and evidence; scroll for more');
  const presenceNote = document.createElement('span');
  presenceNote.id = 'presence-note';
  presenceNote.className = 'presence-note';
  presenceNote.textContent = 'Checking local host.';
  $('presence').append(presenceNote);
  // Preserve the shell contract while applying the approved vocabulary and type roles.
  $('posture-method').classList.remove('num');
  $('feed-h').firstChild.textContent = 'ASSESSMENTS & EVIDENCE ';
  setText('feed-origin', 'snapshot');
  document.querySelectorAll('[data-nav]').forEach(button => {
    button.setAttribute('aria-label', button.textContent.trim());
    button.title = button.textContent.trim();
    button.addEventListener('click', () => { location.hash = button.dataset.nav; });
  });
  window.addEventListener('hashchange', navigate);
  navigate();
  $('specimen-open').onclick = () => $('specimen').showModal();
  $('specimen-close').onclick = () => $('specimen').close();
  $('state-switch').querySelectorAll('button').forEach(button => {
    button.onclick = () => {
      forcedState = button.dataset.force;
      $('state-switch').querySelectorAll('button').forEach(other => other.setAttribute('aria-pressed', String(other === button)));
      renderSnapshot();
      renderCases();
      renderSources();
      $('specimen').close();
    };
  });
  const tokens = ['bg', 'panel', 'raised', 'line', 'ink', 'muted', 'faint', 'accent', 'accent-hi', 'live', 'amber', 'red',
    'band-nominal', 'band-guarded', 'band-elevated', 'band-high', 'band-critical',
    'observed', 'measured', 'provisional', 'fresh', 'stale', 'thin', 'empty', ...categories.map(category => `cat-${category}`)];
  const computed = getComputedStyle(document.documentElement);
  $('swatches').innerHTML = tokens.map(token => `<li><i style="--swatch:var(--${token})"></i>${token}<br>${esc(computed.getPropertyValue(`--${token}`).trim())}</li>`).join('');
  $('freshness').onclick = () => {
    $('toast').hidden = false;
    setText('toast', $('state-banner').textContent);
    setTimeout(() => { $('toast').hidden = true; }, 7000);
  };
  document.querySelectorAll('[data-proj]').forEach(button => {
    button.onclick = () => {
      projection = button.dataset.proj;
      velocity = 0;
      document.querySelectorAll('[data-proj]').forEach(other => other.setAttribute('aria-pressed', String(other === button)));
      drawGlobe();
    };
  });
  const globe = $('globe');
  globe.setAttribute('tabindex', '0');
  globe.setAttribute('aria-label', 'Observed positions. Arrow keys rotate, plus and minus zoom, N and P step through plotted positions, Escape clears the selection. Selecting a position opens the record behind it.');
  let dragTravel = 0;
  globe.addEventListener('pointerdown', event => {
    drag = { x: event.clientX, y: event.clientY };
    dragTravel = 0;
    velocity = 0;
    globe.setPointerCapture(event.pointerId);
  });
  globe.addEventListener('pointermove', event => {
    if (!drag) return;
    dragTravel += Math.abs(event.clientX - drag.x) + Math.abs(event.clientY - drag.y);
    velocity = (event.clientX - drag.x) * .3;
    longitude -= velocity;
    latitude = Math.max(-80, Math.min(80, latitude + (event.clientY - drag.y) * .25));
    drag = { x: event.clientX, y: event.clientY };
    lastInteraction = performance.now();
    drawGlobe();
  });
  const release = () => { drag = null; velocity = -velocity; lastInteraction = performance.now(); };
  globe.addEventListener('pointerup', release);
  globe.addEventListener('click', event => {
    // A rotation ends in a pointerup too, so only a near-stationary press is a
    // selection; 6px of travel is slop for a trackpad, not a drag.
    if (dragTravel > 6) return;
    const uid = event.target instanceof Element ? event.target.closest('[data-uid]')?.dataset.uid : null;
    if (uid) selectPoint(uid); else clearSelection();
  });
  globe.addEventListener('pointercancel', () => { drag = null; velocity = 0; });
  globe.addEventListener('wheel', event => {
    event.preventDefault();
    targetZoom = Math.max(.75, Math.min(2.5, targetZoom * Math.exp(-event.deltaY * .001)));
    lastInteraction = performance.now();
  }, { passive: false });
  globe.addEventListener('keydown', event => {
    // Stepping rather than 500 tab stops: every plotted point is reachable, and
    // the evidence panel is a live region, so the selection is announced.
    if (event.key === 'n' || event.key === 'p') {
      event.preventDefault();
      stepSelection(event.key === 'n' ? 1 : -1);
      return;
    }
    if (event.key === 'Escape' && selectedUid) {
      event.preventDefault();
      clearSelection();
      return;
    }
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', '+', '-', '='].includes(event.key)) return;
    event.preventDefault();
    longitude += event.key === 'ArrowLeft' ? -8 : event.key === 'ArrowRight' ? 8 : 0;
    latitude = Math.max(-80, Math.min(80, latitude + (event.key === 'ArrowUp' ? 8 : event.key === 'ArrowDown' ? -8 : 0)));
    targetZoom = Math.max(.75, Math.min(2.5, targetZoom + (event.key === '-' ? -.1 : ['+', '='].includes(event.key) ? .1 : 0)));
    lastInteraction = performance.now();
    velocity = 0;
    drawGlobe();
  });
  const tick = () => { setText('clock', new Date().toISOString().slice(11, 19)); updateFreshness(); };
  tick();
  setInterval(tick, 1000);
  requestAnimationFrame(animateGlobe);
}

async function refresh() {
  await Promise.allSettled([
    (async () => {
      try {
        const doc = await request('/api/snapshot');
        if (!doc || typeof doc !== 'object' || Array.isArray(doc) || !doc.posture) throw new Error('invalid snapshot payload');
        snapshot = doc;
        snapshotError = '';
      } catch (error) {
        snapshot = null;
        snapshotError = `Snapshot unavailable: ${error.message}.`;
      }
    })(),
    (async () => {
      try { health = await request('/api/health'); }
      catch (error) { health = null; healthError = `Health totals unavailable: ${error.message}.`; }
    })(),
    (async () => {
      try { cases = await request('/api/intel/v1/stories?limit=50'); }
      catch (error) { cases = null; casesError = `Cases unavailable: ${error.message}.`; }
      renderCases();
    })(),
    (async () => {
      try { sources = await request('/api/intel/v1/sources'); }
      catch (error) { sources = null; sourcesError = `Source registry unavailable: ${error.message}.`; }
      renderSources();
    })()
  ]);
  renderSnapshot();
}

setup();
renderSnapshot();
renderCases();
renderSources();
refresh();
probePresence();
request('/static/coastlines.json').then(value => {
  if (!Array.isArray(value)) throw new Error('invalid coastline geometry');
  coastlines = value;
  updateGlobeContent();
}).catch(error => {
  coastError = `Coastline geometry unavailable: ${error.message}.`;
  updateGlobeContent();
});
request('/api/digest').then(value => {
  shell.dataset.digest = typeof value.text === 'string' ? 'available' : 'missing-text';
}).catch(error => {
  shell.dataset.digest = 'unavailable';
  $('presence-note').title = `Digest route unavailable: ${error.message}.`;
});
setInterval(refresh, 60000);
setInterval(probePresence, 60000);
