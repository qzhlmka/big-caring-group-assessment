/* NPRA Monitor dashboard: hash-routed views over the JSON API. The only action is
   starting an extraction (POST api/extract); everything else is read-only. */
'use strict';

const main = document.getElementById('main');
const TZ = 'Asia/Kuala_Lumpur';

// ---------- helpers ----------
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (n) => (n == null ? '–' : Number(n).toLocaleString('en-MY'));
const dt = (iso, opts) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: TZ, ...opts }) : '–');
const when = (iso) => dt(iso, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const day = (d) => (d ? new Date(d + 'T00:00:00+08:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: TZ }) : '–');
const clock = (iso) => dt(iso, { hour: '2-digit', minute: '2-digit', second: '2-digit' });

function ago(iso) {
  if (!iso) return '';
  const s = (Date.now() - Date.parse(iso)) / 1000;
  if (s < 0) { const m = Math.round(-s / 60); return m < 90 ? `in ${m} min` : `in ${Math.round(m / 60)} h`; }
  if (s < 90) return 'just now';
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 129600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}
function dur(s) {
  if (s == null) return '–';
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`;
}
const RUN_BADGE = { ok: ['b-ok', 'OK'], failed: ['b-bad', 'Failed'], crashed: ['b-bad', 'Crashed'], running: ['b-info', 'Running'], abandoned: ['b-mute', 'Abandoned'] };
const runBadge = (st) => { const [c, t] = RUN_BADGE[st] || ['b-mute', st]; return `<span class="badge ${c}">${t}</span>`; };
const TRIGGERS = { scheduled: 'Scheduled', manual: 'Manual', cli: 'Command line' };
const trigger = (t) => (t ? TRIGGERS[t] || t : '–');
const docBadge = (st) => (st === 'ok' ? '<span class="badge b-ok">Stored</span>' : '<span class="badge b-bad">Failed</span>');
const levelBadge = (lv) => `<span class="lv ${esc(lv)}">${esc(lv)}</span>`;

async function api(path) {
  const r = await fetch(path, { headers: { Accept: 'application/json' } });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { msg = (await r.json()).detail || msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return r.headers.get('content-type')?.includes('json') ? r.json() : r.text();
}

function toast(message, kind = 'info') {
  let region = document.getElementById('toasts');
  if (!region) {
    region = document.createElement('div');
    region.id = 'toasts'; region.className = 'toast-region';
    region.setAttribute('role', 'status'); region.setAttribute('aria-live', 'polite');
    document.body.append(region);
  }
  region.innerHTML = `<div class="toast ${kind}">${esc(message)}</div>`;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { region.innerHTML = ''; }, 7000);
}

async function startExtraction(btn) {
  const dca = btn.dataset.dca ? Number(btn.dataset.dca) : null;
  if (dca && !confirm(`Download DCA${dca} again and re-parse it? Its stored rows will be replaced by the new result.`)) return;
  const label = btn.textContent;
  btn.disabled = true; btn.textContent = 'Starting…';
  try {
    const r = await fetch('api/extract', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'npra-dashboard' },
      body: JSON.stringify(dca ? { dca } : {}),
    });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || `${r.status} ${r.statusText}`);
    toast(dca ? `Re-extracting DCA${dca} (run #${body.run_id}).` : `Extraction started (run #${body.run_id}).`);
    location.hash = `#/runs/${body.run_id}`;
  } catch (e) {
    toast(e.message, 'error');
    btn.disabled = false; btn.textContent = label;
  }
}

/** Disable extraction buttons while any run is in progress (here or the daily job). */
async function syncExtractButtons() {
  const btns = [...document.querySelectorAll('[data-action="extract"]')];
  if (!btns.length) return;
  let st = { running: false };
  try { st = await api('api/extract'); } catch { /* leave enabled; the server still guards */ }
  btns.forEach((b) => {
    b.disabled = st.running;
    if (st.running) { b.textContent = 'Extraction running…'; b.title = st.run_id ? `Run #${st.run_id} is in progress` : ''; }
  });
}

function parseHash() {
  const [path, query = ''] = location.hash.replace(/^#/, '').split('?');
  const parts = path.split('/').filter(Boolean);
  return { parts, params: new URLSearchParams(query) };
}
function setQuery(base, obj) {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => { if (v !== '' && v != null) p.set(k, v); });
  const qs = p.toString();
  history.replaceState(null, '', `#${base}${qs ? '?' + qs : ''}`);
}

function bars(rows, labelKey, label = (v) => v) {
  if (!rows.length) return '<p class="empty">No data.</p>';
  const max = Math.max(...rows.map((r) => r.n));
  return rows.map((r) => `<div class="hbar"><span>${esc(label(r[labelKey]))}</span><i style="width:${(r.n / max * 100).toFixed(1)}%"></i><span>${num(r.n)}</span></div>`).join('');
}

function logRows(logs, { showRun = false } = {}) {
  if (!logs.length) return '<p class="empty">No log entries.</p>';
  return `<div class="log">${logs.map((l) => `
    <div class="row ${esc(l.level)}">
      <span class="t">${showRun ? `<a href="#/runs/${l.run_id}">#${l.run_id}</a> ` : ''}${clock(l.ts)}</span>
      ${levelBadge(l.level)}
      <span class="msg">${esc(l.message)}<small>${esc(l.logger)}</small>
        ${l.traceback ? `<details class="tb"><summary>Traceback</summary><pre>${esc(l.traceback)}</pre></details>` : ''}
      </span>
    </div>`).join('')}</div>`;
}

// Line icons (Lucide shapes), same style as HealthLink's icon set.
const ICON_PATHS = {
  activity: ['M22 12h-4l-3 9L9 3l-3 9H2'],
  clock: ['M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0', 'M12 6v6l4 2'],
  file: ['M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z', 'M14 2v4a2 2 0 0 0 2 2h4', 'M9 13h6', 'M9 17h6'],
  table: ['M8 6h13', 'M8 12h13', 'M8 18h13', 'M3 6h.01', 'M3 12h.01', 'M3 18h.01'],
  terminal: ['m4 17 6-6-6-6', 'M12 19h8'],
};
const icon = (name, size = 24) => `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name].map((d) => `<path d="${d}"/>`).join('')}</svg>`;

/** Page header: the same hero band as HealthLink. eyebrow/lede may contain markup. */
function head({ icon: ic, eyebrow, title, lede = '', actions = '' }) {
  return `<section class="hero"><div class="wrap hero-inner">
    <span class="hero-icon">${icon(ic, 26)}</span>
    <div class="hero-text"><p class="eyebrow">${eyebrow}</p><h1>${title}</h1>${lede ? `<p class="lede">${lede}</p>` : ''}</div>
    ${actions ? `<div class="hero-actions">${actions}</div>` : ''}
  </div></section>`;
}

// ---------- views ----------
const views = {
  async overview() {
    const s = await api('api/summary');
    const t = s.totals, last = s.last_run, doc = s.latest_document;
    const HEALTH = {
      healthy: ['Healthy', last ? `Last run ${ago(last.started_at)} (${when(last.started_at)}): ${last.new_docs ? `${last.new_docs} new document(s), ${num(last.rows_inserted)} rows.` : 'nothing new.'}` : ''],
      attention: ['Needs attention', last?.error ? `Run #${last.id} crashed: ${last.error}` : (t.failed_documents ? `${t.failed_documents} document(s) failed to store and will be retried.` : `Run #${last?.id} had ${last?.failures} failure(s).`)],
      stale: ['No recent run', `The last run was ${ago(last?.started_at)}. Check the schedule is installed and the Mac has been awake.`],
      never_run: ['Not run yet', 'Run `python -m npra run` to backfill.'],
    };
    const [title, msg] = HEALTH[s.health];
    const runs = (await api('api/runs')).slice(0, 8);
    return `
      ${head({ icon: 'activity', eyebrow: 'NPRA new products approved', title: 'Overview',
        lede: `Watching <a href="${esc(s.source_url)}" target="_blank" rel="noopener">NPRA's monthly approval lists</a> from DCA404 and storing every row.`,
        actions: `<button class="btn" type="button" data-action="refresh">Refresh</button>
          <button class="btn btn-primary" type="button" data-action="extract">Run extraction now</button>` })}
      <div class="wrap page">
      <div class="banner ${s.health}" role="status"><span class="dot" aria-hidden="true"></span>
        <div><strong>${title}</strong><p>${esc(msg)}${last && (last.status === 'failed' || last.status === 'crashed') ? ` <a href="#/runs/${last.id}">View run #${last.id}</a>` : ''}</p></div></div>
      <ul class="facts">
        <li><span>Documents stored</span><b>${num(t.documents)}</b></li>
        <li><span>Approval rows</span><b>${num(t.approvals)}</b></li>
        <li><span>Registration numbers</span><b>${num(t.reg_nos)}</b></li>
        <li><span>Latest document</span><b>${doc ? `<a href="#/documents/${doc.dca_no}">DCA${doc.dca_no}</a> · ${day(doc.meeting_date)}` : '–'}</b></li>
        <li><span>Runs recorded</span><b>${num(t.runs)}</b></li>
      </ul>
      <div class="grid2">
        <section class="section"><header><div><h2>Recent runs</h2></div><a href="#/runs">All runs</a></header>
          ${runsTable(runs, { compact: true })}</section>
        <section class="section"><header><div><h2>Recent warnings and errors</h2></div><a href="#/logs?level=problems">All logs</a></header>
          <div class="card">${s.recent_problems.length ? logRows(s.recent_problems, { showRun: true }) : '<p class="empty">None recorded.</p>'}</div></section>
      </div></div>`;
  },

  async runs() {
    const runs = await api('api/runs');
    return `${head({ icon: 'clock', eyebrow: 'Extraction history', title: 'Runs', lede: 'Every time the monitor checked NPRA. Open a run for its documents and full log.' })}
      <div class="wrap page">${runsTable(runs)}</div>`;
  },

  async run(id) {
    const r = await api(`api/runs/${id}`);
    if (r.status === 'running') {
      // Follow the run live until it finishes.
      const here = location.hash;
      setTimeout(() => { if (location.hash === here) render(); }, 2000);
    }
    return `
      ${head({ icon: 'clock', eyebrow: '<a href="#/runs">Runs</a> /', title: `Run #${r.id} ${runBadge(r.status)}`, lede: `${when(r.started_at)} · ${ago(r.started_at)}${r.status === 'running' ? ' · updating live' : ''}` })}
      <div class="wrap page"><div class="card"><dl class="kv">
        <dt>Started by</dt><dd>${trigger(r.trigger)}</dd>
        <dt>Started</dt><dd>${when(r.started_at)}</dd>
        <dt>Finished</dt><dd>${r.finished_at ? when(r.finished_at) : 'Not finished'} ${r.duration_s != null ? `(${dur(r.duration_s)})` : ''}</dd>
        <dt>Documents listed</dt><dd>${num(r.links_found)}</dd>
        <dt>New documents</dt><dd>${num(r.new_docs)}</dd>
        <dt>Rows added</dt><dd>${num(r.rows_inserted)}</dd>
        <dt>Failures</dt><dd>${num(r.failures)}</dd>
      </dl></div>
      ${r.error ? `<div class="errbox"><strong>Run crashed:</strong> <span class="mono">${esc(r.error)}</span> — the full traceback is in the log below.</div>` : ''}
      <section class="section"><header><div><h2>Documents processed</h2><p>Stored or failed during this run.</p></div></header>
        ${r.documents.length ? docsTable(r.documents) : `<div class="card"><p class="note">${r.status === 'running' ? 'Documents appear here as they are stored.' : r.status === 'crashed' ? 'The run stopped before processing any documents.' : r.new_docs ? 'This run predates per-run document tracking; see the Documents page.' : 'Nothing new to process.'}</p></div>`}</section>
      <section class="section"><header><div><h2>Log</h2><p>${r.logs.length} line(s).</p></div>
        ${r.logs.length ? `<div class="seg" role="group" aria-label="Log level">
          <button type="button" data-loglevel="all" aria-pressed="true">All</button>
          <button type="button" data-loglevel="problems" aria-pressed="false">Warnings and errors</button></div>` : ''}</header>
        <div class="card" id="runlog">${r.logs.length ? logRows(r.logs) : '<p class="note">No log stored. Runs before log capture was added only kept counts; their output is in the scheduler log on the Logs page.</p>'}</div></section></div>`;
  },

  async documents() {
    const docs = await api('api/documents');
    return `${head({ icon: 'file', eyebrow: 'Source PDFs', title: 'Documents', lede: 'One PDF per PBKD meeting, newest first. Open one to see what was extracted from it.' })}
      <div class="wrap page">${docsTable(docs, Math.max(...docs.map((d) => d.row_count || 0)))}</div>`;
  },

  async document(dca) {
    const d = await api(`api/documents/${dca}`);
    return `
      ${head({ icon: 'file', eyebrow: '<a href="#/documents">Documents</a> /', title: `DCA${d.dca_no} ${docBadge(d.status)}`,
        lede: `PBKD meeting ${day(d.meeting_date)} · ${num(d.row_count)} rows over ${num(d.pages)} pages`,
        actions: `${d.pdf_available ? `<a class="btn btn-primary" href="files/${d.dca_no}.pdf" target="_blank" rel="noopener">Open stored PDF</a>` : ''}
          <a class="btn" href="${esc(d.url)}" target="_blank" rel="noopener">Source on NPRA</a>
          <button class="btn" type="button" data-action="extract" data-dca="${d.dca_no}">Re-extract</button>` })}
      <div class="wrap page">
      ${d.error ? `<div class="errbox"><strong>Last attempt failed:</strong> ${esc(d.error)}</div>` : ''}
      <div class="grid2">
        <div class="card"><dl class="kv">
          <dt>Link text</dt><dd>${esc(d.label)}</dd>
          <dt>Processed</dt><dd>${when(d.processed_at)}${d.run_id ? ` · <a href="#/runs/${d.run_id}">run #${d.run_id}</a>` : ''}</dd>
          <dt>Stored file</dt><dd class="mono">${esc(d.pdf_path || '–')}</dd>
          <dt>SHA-256</dt><dd class="mono">${esc(d.sha256 || '–')}</dd>
        </dl></div>
        <div class="card"><div class="bars"><h2>By status</h2>${bars(d.by_status, 'status', (v) => v.replace(/_/g, ' '))}</div></div>
      </div>
      <section class="section"><header><div><h2>By category</h2></div></header>
        <div class="card"><div class="bars">${bars(d.by_category, 'category')}</div></div></section>
      <section class="section"><header><div><h2>Extracted rows</h2><p>Click a row to see the text exactly as it appeared in the PDF.</p></div></header>
        <div id="explorer" data-dca="${d.dca_no}"></div></section></div>`;
  },

  async approvals() {
    return `${head({ icon: 'table', eyebrow: 'Extracted data', title: 'Approvals', lede: 'Every row extracted from every document. Search by registration number, product, holder or manufacturer.' })}
      <div class="wrap page"><div id="explorer"></div></div>`;
  },

  async logs() {
    return `${head({ icon: 'terminal', eyebrow: 'Diagnostics', title: 'Logs', lede: 'Everything the monitor logged, newest first, including parser warnings and full tracebacks.' })}
      <div class="wrap page"><div class="filters">
        <div class="seg" role="group" aria-label="Log level">
          <button type="button" data-lv="" aria-pressed="false">All</button>
          <button type="button" data-lv="problems" aria-pressed="false">Warnings and errors</button>
          <button type="button" data-lv="ERROR" aria-pressed="false">Errors</button></div>
      </div>
      <div class="card" id="logs"><p class="empty">Loading…</p></div>
      <section class="section"><header><div><h2>Scheduler log</h2><p>Last 200 lines of <code>data/monitor.log</code>, written by the launchd job. Shows problems that happen before Python starts.</p></div>
        <button class="btn" type="button" data-action="reload-sched">Reload</button></header>
        <pre class="plain" id="sched">Loading…</pre></section></div>`;
  },
};

/** compact: the narrower overview card drops "By" and "Listed"; the Runs page shows all. */
function runsTable(runs, { compact = false } = {}) {
  if (!runs.length) return '<div class="card"><p class="empty">No runs yet.</p></div>';
  return `<div class="tw"><table>
    <thead><tr><th>Run</th><th>Started</th>${compact ? '' : '<th>By</th>'}<th>Duration</th>${compact ? '' : '<th>Listed</th>'}<th>New</th><th>Rows</th><th>Issues</th><th>Status</th></tr></thead>
    <tbody>${runs.map((r) => `<tr class="link" data-href="#/runs/${r.id}">
      <td class="nw"><a href="#/runs/${r.id}">#${r.id}</a></td>
      <td class="nw">${when(r.started_at)}</td>${compact ? '' : `<td class="nw">${trigger(r.trigger)}</td>`}<td class="n">${dur(r.duration_s)}</td>
      ${compact ? '' : `<td class="n">${num(r.links_found)}</td>`}<td class="n">${num(r.new_docs)}</td><td class="n">${num(r.rows_inserted)}</td>
      <td class="n">${r.problems ? `<span class="badge b-warn">${r.problems}</span>` : (r.log_lines ? '0' : '<span title="No log stored for this run">–</span>')}</td>
      <td>${runBadge(r.status)}</td></tr>`).join('')}</tbody></table></div>`;
}

function docsTable(docs, max) {
  return `<div class="tw"><table>
    <thead><tr><th>Document</th><th>Meeting</th><th>Rows</th><th>Status</th><th>Processed</th>${max ? '<th>SHA-256</th>' : ''}</tr></thead>
    <tbody>${docs.map((d) => `<tr class="link" data-href="#/documents/${d.dca_no}">
      <td class="nw"><a href="#/documents/${d.dca_no}">DCA${d.dca_no}</a></td>
      <td class="nw">${day(d.meeting_date)}</td>
      <td class="n">${num(d.row_count)}${max ? `<span class="inbar" style="width:${Math.round((d.row_count || 0) / max * 80)}px"></span>` : ''}</td>
      <td>${docBadge(d.status)}${d.error ? `<div style="color:var(--danger);font-size:12px">${esc(d.error)}</div>` : ''}</td>
      <td class="nw">${when(d.processed_at)}</td>
      ${max ? `<td><span class="tag">${esc(d.sha_short || '')}</span></td>` : ''}</tr>`).join('')}</tbody></table></div>`;
}

// ---------- approvals explorer (Approvals page and inside a document) ----------
let facetsCache = null;
async function mountExplorer(el, params) {
  const fixedDca = el.dataset.dca ? Number(el.dataset.dca) : null;
  const facets = facetsCache || (facetsCache = await api('api/facets'));
  const st = { q: params.get('q') || '', dca: fixedDca || params.get('dca') || '', status: params.get('status') || '', category: params.get('category') || '', page: Number(params.get('page') || 1) };
  const opt = (list, cur, label) => list.map((f) => `<option value="${esc(f.value)}" ${String(f.value) === String(cur) ? 'selected' : ''}>${esc(label(f))}</option>`).join('');
  el.innerHTML = `
    <form class="filters" role="search">
      <label>Search<input type="search" name="q" value="${esc(st.q)}" placeholder="MAL…, product, holder…"></label>
      ${fixedDca ? '' : `<label>Document<select name="dca"><option value="">All documents</option>${opt(facets.documents, st.dca, (f) => `DCA${f.value} · ${day(f.meeting_date)}`)}</select></label>`}
      <label>Status<select name="status"><option value="">Any status</option>${opt(facets.statuses, st.status, (f) => `${f.value} (${num(f.n)})`)}</select></label>
      <label>Category<select name="category"><option value="">Any category</option>${opt(facets.categories, st.category, (f) => `${f.value} (${num(f.n)})`)}</select></label>
      <button class="btn" type="reset">Clear</button>
    </form>
    <div id="results"><p class="empty">Loading…</p></div>`;
  const form = el.querySelector('form');
  const results = el.querySelector('#results');
  let timer;

  async function load() {
    if (!fixedDca) setQuery('/approvals', { q: st.q, dca: st.dca, status: st.status, category: st.category, page: st.page > 1 ? st.page : '' });
    const qs = new URLSearchParams({ page: st.page, page_size: 50 });
    ['q', 'dca', 'status', 'category'].forEach((k) => st[k] && qs.set(k, st[k]));
    let data;
    try { data = await api(`api/approvals?${qs}`); } catch (e) { results.innerHTML = `<div class="errbox">${esc(e.message)}</div>`; return; }
    const pages = Math.max(1, Math.ceil(data.total / data.page_size));
    results.innerHTML = `
      <div class="tw"><table>
        <thead><tr>${fixedDca ? '' : '<th>Doc</th>'}<th>Row</th><th>Reg. no.</th><th>Product</th><th>Holder</th><th>Manufacturer</th><th>Status</th><th>Category</th><th>Registered</th><th>Expiry</th></tr></thead>
        <tbody>${data.rows.length ? data.rows.map((r) => `
          <tr class="link" data-row="${r.id}" aria-expanded="false">
            ${fixedDca ? '' : `<td class="nw"><a href="#/documents/${r.dca_no}">DCA${r.dca_no}</a></td>`}
            <td class="n">${r.row_no}</td><td class="nw mono">${esc(r.reg_no)}</td><td>${esc(r.product_name)}</td>
            <td>${esc(r.holder)}</td><td>${esc(r.manufacturer)}</td><td><span class="tag">${esc(r.status)}</span></td>
            <td>${esc(r.category)}</td><td class="nw">${esc(r.register_date || '–')}</td><td class="nw">${esc(r.expiry_date || '–')}</td></tr>
          <tr hidden data-detail="${r.id}"><td class="detail" colspan="${fixedDca ? 9 : 10}"><dl class="kv" style="padding:0">
            <dt>PDF text: status</dt><dd>${esc(r.status_raw)}</dd>
            <dt>PDF text: category</dt><dd>${esc(r.category_raw)}</dd>
            <dt>PDF text: dates</dt><dd class="mono">${esc(r.register_date_raw)} → ${esc(r.expiry_date_raw)}</dd>
            <dt>PDF page</dt><dd>${r.page}${r.ref_no ? ` · Ref. no. <span class="mono">${esc(r.ref_no)}</span>` : ''}</dd>
          </dl></td></tr>`).join('') : `<tr><td colspan="10" class="empty">No rows match.</td></tr>`}</tbody></table></div>
      <div class="pager"><span>${num(data.total)} row(s) · page ${data.page} of ${pages}</span>
        <button class="btn" type="button" data-page="${st.page - 1}" ${st.page <= 1 ? 'disabled' : ''}>Previous</button>
        <button class="btn" type="button" data-page="${st.page + 1}" ${st.page >= pages ? 'disabled' : ''}>Next</button></div>`;
  }

  form.addEventListener('input', (e) => {
    st[e.target.name] = e.target.value; st.page = 1;
    clearTimeout(timer); timer = setTimeout(load, e.target.type === 'search' ? 250 : 0);
  });
  form.addEventListener('submit', (e) => e.preventDefault());
  form.addEventListener('reset', () => { Object.assign(st, { q: '', dca: fixedDca || '', status: '', category: '', page: 1 }); setTimeout(load); });
  results.addEventListener('click', (e) => {
    const pg = e.target.closest('[data-page]');
    if (pg && !pg.disabled) { st.page = Number(pg.dataset.page); load(); results.scrollIntoView({ block: 'start' }); return; }
    if (e.target.closest('a')) return;
    const tr = e.target.closest('tr[data-row]');
    if (tr) {
      const det = results.querySelector(`tr[data-detail="${tr.dataset.row}"]`);
      det.hidden = !det.hidden; tr.classList.toggle('open', !det.hidden); tr.setAttribute('aria-expanded', String(!det.hidden));
    }
  });
  await load();
}

async function mountLogs(params) {
  const box = document.getElementById('logs');
  const btns = [...document.querySelectorAll('[data-lv]')];
  let level = params.get('level') ?? 'problems';
  async function load() {
    btns.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lv === level)));
    setQuery('/logs', { level });
    try {
      const rows = await api(`api/logs?limit=500${level ? `&level=${level}` : ''}`);
      box.innerHTML = rows.length ? logRows(rows, { showRun: true }) : '<p class="empty">Nothing at this level. Runs recorded before log capture was added have no stored log.</p>';
    } catch (e) { box.innerHTML = `<p class="empty">${esc(e.message)}</p>`; }
  }
  btns.forEach((b) => b.addEventListener('click', () => { level = b.dataset.lv; load(); }));
  await Promise.all([load(), loadSched()]);
}
async function loadSched() {
  const el = document.getElementById('sched');
  try { const t = await api('api/scheduler-log?lines=200'); el.textContent = t || '(empty: the scheduled job has not run yet)'; el.scrollTop = el.scrollHeight; }
  catch (e) { el.textContent = e.message; }
}

// ---------- router ----------
async function render() {
  const { parts, params } = parseHash();
  const [section = 'overview', id] = parts;
  document.querySelectorAll('nav a').forEach((a) => {
    if (a.dataset.route === section) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  const view = id && section === 'runs' ? () => views.run(id) : id && section === 'documents' ? () => views.document(id) : views[section];
  if (!view) { main.innerHTML = '<div class="wrap page"><h1>Not found</h1></div>'; return; }
  try {
    main.innerHTML = await view();
  } catch (e) {
    main.innerHTML = `<div class="wrap page"><div class="errbox"><strong>Could not load this page.</strong> ${esc(e.message)}</div></div>`;
    return;
  }
  document.title = `${main.querySelector('h1')?.textContent.trim() || 'NPRA Monitor'} · NPRA Monitor`;
  const ex = document.getElementById('explorer');
  if (ex) await mountExplorer(ex, params);
  if (section === 'logs') await mountLogs(params);
  syncExtractButtons();
}

main.addEventListener('click', (e) => {
  if (e.target.closest('[data-action="refresh"]')) { render(); return; }
  const ex = e.target.closest('[data-action="extract"]');
  if (ex) { if (!ex.disabled) startExtraction(ex); return; }
  if (e.target.closest('[data-action="reload-sched"]')) { loadSched(); return; }
  const lvl = e.target.closest('[data-loglevel]');
  if (lvl) {
    lvl.parentElement.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === lvl)));
    document.querySelectorAll('#runlog .row').forEach((row) => {
      row.hidden = lvl.dataset.loglevel === 'problems' && row.classList.contains('INFO');
    });
    return;
  }
  const tr = e.target.closest('tr[data-href]');
  if (tr && !e.target.closest('a')) location.hash = tr.dataset.href;
});

async function scheduleNote() {
  try {
    const s = await api('api/summary');
    const sc = s.schedule;
    document.getElementById('schedule-note').innerHTML = sc.installed && sc.readable
      ? `Daily at <b>${sc.time}</b> · next ${ago(sc.next_run)}`
      : 'Not scheduled on this machine';
  } catch { /* summary failure is shown on the page itself */ }
}

window.addEventListener('hashchange', () => { render(); main.focus({ preventScroll: true }); window.scrollTo(0, 0); });
render();
scheduleNote();
setInterval(scheduleNote, 60_000);
