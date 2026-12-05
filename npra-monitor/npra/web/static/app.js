/* NPRA Monitor dashboard, written for non-technical readers: monthly lists,
   products and checks in plain language, with the technical detail (DCA
   numbers, hashes, logs, tracebacks) kept one click away.
   The only action is starting a check (POST api/extract); the rest is read-only. */
'use strict';

const main = document.getElementById('main');
const TZ = 'Asia/Kuala_Lumpur';

// ---------- formatting ----------
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (n) => (n == null ? '–' : Number(n).toLocaleString('en-MY'));
const plural = (n, one, many = one + 's') => `${num(n)} ${n === 1 ? one : many}`;
const dt = (iso, opts) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: TZ, ...opts }) : '–');
const clock = (iso) => dt(iso, { hour: 'numeric', minute: '2-digit', hour12: true }).replace(/\s?(am|pm)$/i, (m) => m.toUpperCase());
const day = (d) => (d ? new Date(d + 'T00:00:00+08:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: TZ }) : '–');
const monthYear = (d) => (d ? new Date(d + 'T00:00:00+08:00').toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: TZ }) : '');
const dayKey = (iso) => dt(iso, { year: 'numeric', month: '2-digit', day: '2-digit' });

/** "Today, 2:11 PM", "Yesterday, 1:28 PM" or "3 Dec 2026, 9:00 AM". */
function when(iso) {
  if (!iso) return '–';
  const k = dayKey(iso);
  if (k === dayKey(new Date().toISOString())) return `Today, ${clock(iso)}`;
  if (k === dayKey(new Date(Date.now() - 864e5).toISOString())) return `Yesterday, ${clock(iso)}`;
  return `${dt(iso, { day: 'numeric', month: 'short', year: 'numeric' })}, ${clock(iso)}`;
}
function ago(iso) {
  if (!iso) return '';
  const s = (Date.now() - Date.parse(iso)) / 1000;
  if (s < 0) { const m = Math.round(-s / 60); return m < 90 ? `in ${m} minutes` : `in ${Math.round(m / 60)} hours`; }
  if (s < 90) return 'just now';
  if (s < 5400) return `${Math.round(s / 60)} minutes ago`;
  if (s < 129600) return `${Math.round(s / 3600)} hours ago`;
  return `${Math.round(s / 86400)} days ago`;
}
const took = (s) => (s == null ? '–' : s < 60 ? `${s} seconds` : `${Math.round(s / 60)} min`);

// Plain names for NPRA's approval types and categories.
const TYPES = {
  NEW_PRODUCT: 'New product', RENEWAL: 'Renewal', CHANGE_OF_HOLDER: 'New license holder',
  CHANGE_OF_SITE: 'New manufacturing site', UNKNOWN: 'Other',
};
const TYPE_HELP = {
  NEW_PRODUCT: 'Approved for sale for the first time',
  RENEWAL: 'Existing registration renewed for another period',
  CHANGE_OF_HOLDER: 'Registration moved to a different company',
  CHANGE_OF_SITE: 'Now made at a different factory',
};
const typeLabel = (t) => TYPES[t] || t;
const sentence = (s) => s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
function categoryLabel(c) {
  if (!c) return '–';
  const i = c.indexOf('-');
  const parts = i < 0 ? [c] : [c.slice(0, i), c.slice(i + 1)];
  return parts.map((p) => sentence(p.trim()).replace(/(\S)\(/g, '$1 (').replace(/\b(feo|nce)\b/gi, (m) => m.toUpperCase())).join(' · ');
}

// Monthly list names: "November 2026 list"; when a month had two meetings,
// the date is added ("March 2025 list (25 Mar)").
let listIndex = null;
async function loadLists() {
  try { listIndex = await api('api/documents'); } catch { listIndex = []; }
}
function listName(dca, meetingDate) {
  const m = monthYear(meetingDate);
  if (!m) return `List ${dca}`;
  const sameMonth = (listIndex || []).filter((d) => monthYear(d.meeting_date) === m);
  return sameMonth.length > 1 ? `${m} list (${new Date(meetingDate + 'T00:00:00+08:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })})` : `${m} list`;
}
const ref = (dca) => `<span class="ref" title="NPRA's reference for this list">DCA${dca}</span>`;

// Checks ("runs") in plain words.
const TRIGGERS = { scheduled: 'Automatic', manual: 'Manual', cli: 'Command line' };
const trigger = (t) => (t ? TRIGGERS[t] || t : '–');
const RESULT = {
  ok: ['b-ok', 'Done'], failed: ['b-bad', 'Problem'], crashed: ['b-bad', 'Stopped'],
  running: ['b-info', 'Checking…'], abandoned: ['b-mute', 'Interrupted'],
};
const resultBadge = (st) => { const [c, t] = RESULT[st] || ['b-mute', st]; return `<span class="badge ${c}">${t}</span>`; };
function checkSummary(r) {
  if (r.status === 'running') return 'Checking NPRA for new lists…';
  if (r.status === 'crashed') return `Stopped: ${friendlyError(r.error)}`;
  if (r.status === 'abandoned') return 'Interrupted before it finished (the computer may have gone to sleep).';
  const parts = [];
  if (r.new_docs) parts.push(`Added ${plural(r.new_docs, 'list')} · ${plural(r.rows_inserted, 'product')}`);
  if (r.failures) parts.push(`${plural(r.failures, 'list')} couldn't be read`);
  return parts.join(' · ') || 'No new lists';
}

/** Turn a technical error into one sentence anyone can act on. */
function friendlyError(msg) {
  const m = String(msg || '');
  if (/No DCA links found/i.test(m)) return "NPRA's page didn't show any lists. The website may be down or its layout may have changed.";
  if (/Executable doesn't exist|playwright install/i.test(m)) return "this computer isn't set up to download from NPRA yet.";
  if (/net::|timeout|Timeout|ECONN|getaddrinfo|download failed/i.test(m)) return "couldn't reach the NPRA website.";
  if (/missing row numbers|duplicate row numbers|malformed registration/i.test(m)) return "the list's table didn't read cleanly, so it wasn't saved. It will be tried again.";
  if (/unparsed date/i.test(m)) return 'a date in the list was in an unusual format.';
  if (/row before any header|non-numeric row/i.test(m)) return 'part of a table in the PDF was skipped because it had no column headings.';
  return 'something unexpected went wrong.';
}

// ---------- plumbing ----------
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

function parseHash() {
  const [path, query = ''] = location.hash.replace(/^#/, '').split('?');
  return { parts: path.split('/').filter(Boolean), params: new URLSearchParams(query) };
}
function setQuery(base, obj) {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => { if (v !== '' && v != null) p.set(k, v); });
  const qs = p.toString();
  history.replaceState(null, '', `#${base}${qs ? '?' + qs : ''}`);
}

// ---------- starting a check ----------
async function startCheck(btn) {
  const dca = btn.dataset.dca ? Number(btn.dataset.dca) : null;
  if (dca && !confirm('Download this list again from NPRA and re-read it?\n\nUse this if the products look wrong. It takes about a minute; the products shown for this list will be replaced, and the list will need reviewing again.')) return;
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
    toast(dca ? 'Downloading the list again. This page will update when it finishes.' : 'Checking NPRA for new lists. This page will update when it finishes.');
    location.hash = `#/runs/${body.run_id}`;
  } catch (e) {
    toast(e.message, 'error');
    btn.disabled = false; btn.textContent = label;
  }
}

/** Disable the check buttons while a check is already going (here or the daily one). */
async function syncCheckButtons() {
  const btns = [...document.querySelectorAll('[data-action="extract"]')];
  if (!btns.length) return;
  let st = { running: false };
  try { st = await api('api/extract'); } catch { /* the server still guards */ }
  btns.forEach((b) => {
    b.disabled = st.running;
    if (st.running) { b.textContent = 'Check in progress…'; b.title = 'A check is already running. It usually takes under a minute.'; }
  });
}

// ---------- shared pieces ----------
const ICON_PATHS = {
  activity: ['M22 12h-4l-3 9L9 3l-3 9H2'],
  clock: ['M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0', 'M12 6v6l4 2'],
  file: ['M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z', 'M14 2v4a2 2 0 0 0 2 2h4', 'M9 13h6', 'M9 17h6'],
  pill: ['m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z', 'm8.5 8.5 7 7'],
  alert: ['M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0', 'M12 8v4', 'M12 16h.01'],
};
const icon = (name, size = 24) => `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name].map((d) => `<path d="${d}"/>`).join('')}</svg>`;

function head({ icon: ic, eyebrow, title, lede = '', actions = '' }) {
  return `<section class="hero"><div class="wrap hero-inner">
    <span class="hero-icon">${icon(ic, 26)}</span>
    <div class="hero-text"><p class="eyebrow">${eyebrow}</p><h1>${title}</h1>${lede ? `<p class="lede">${lede}</p>` : ''}</div>
    ${actions ? `<div class="hero-actions">${actions}</div>` : ''}
  </div></section>`;
}

function bars(rows, labelKey, label = (v) => v, help = () => '') {
  if (!rows.length) return '<p class="empty">Nothing to show.</p>';
  const max = Math.max(...rows.map((r) => r.n));
  return rows.map((r) => `<div class="hbar"><span>${esc(label(r[labelKey]))}${help(r[labelKey]) ? `<small>${esc(help(r[labelKey]))}</small>` : ''}</span><i style="width:${(r.n / max * 100).toFixed(1)}%"></i><span>${num(r.n)}</span></div>`).join('');
}

function techLog(logs, { showRun = false, open = false } = {}) {
  if (!logs.length) return '<p class="note">Nothing was recorded.</p>';
  return `<div class="log">${logs.map((l) => `
    <div class="row ${esc(l.level)}">
      <span class="t">${showRun ? `<a href="#/runs/${l.run_id}">#${l.run_id}</a> ` : ''}${dt(l.ts, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
      <span class="lv ${esc(l.level)}">${esc(l.level)}</span>
      <span class="msg">${esc(l.message)}
        ${l.traceback ? `<details class="tb"${open ? ' open' : ''}><summary>Traceback</summary><pre>${esc(l.traceback)}</pre></details>` : ''}
      </span>
    </div>`).join('')}</div>`;
}

const tech = (title, body, open = false) =>
  `<details class="tech"${open ? ' open' : ''}><summary>${esc(title)}</summary><div class="tech-body">${body}</div></details>`;

// ---------- pages ----------
const views = {
  async overview() {
    const s = await api('api/summary');
    const t = s.totals, last = s.last_run, latest = s.latest_document;
    const [detail, newest] = latest ? await Promise.all([
      api(`api/documents/${latest.dca_no}`),
      api(`api/approvals?dca=${latest.dca_no}&status=NEW_PRODUCT&page_size=6`),
    ]) : [null, null];

    const lastLine = last ? `Last checked ${ago(last.started_at)}: ${checkSummary(last).replace(/^./, (c) => c.toLowerCase())}` : '';
    const STATUS = {
      healthy: ['Everything is up to date', `${lastLine}.`],
      attention: ['Something needs a look', last?.status === 'crashed'
        ? `The last check (${when(last.started_at)}) stopped early because ${friendlyError(last.error)}`
        : t.failed_documents ? `${plural(t.failed_documents, 'monthly list')} couldn't be read and will be tried again automatically.`
          : `The last check had a problem: ${checkSummary(last)}.`],
      stale: ['Not checked recently', `The last check was ${ago(last?.started_at)}. Automatic checks only run while this computer is on. You can check now with the button above.`],
      never_run: ['No lists collected yet', 'Press "Check for new lists now" to download them.'],
    };
    const [title, msg] = STATUS[s.health];
    const recent = (await api('api/runs')).slice(0, 5);
    const first = listIndex?.length ? listIndex[listIndex.length - 1] : null;

    return `
      ${head({ icon: 'activity', eyebrow: 'NPRA approved products tracker', title: 'Overview',
        lede: `After each monthly meeting, Malaysia's drug regulator (NPRA) publishes a PDF listing the medicines and health products it approved. This tool collects every list since January 2025, turns them into a searchable table, and checks for new ones automatically.`,
        actions: '<button class="btn btn-primary" type="button" data-action="extract">Check for new lists now</button>' })}
      <div class="wrap page">
      ${s.pending_reviews.length ? `<div class="banner review" role="status"><span class="dot" aria-hidden="true"></span>
        <div><strong>${plural(s.pending_reviews.length, 'new list needs', 'new lists need')} a quick review</strong>
          <p>A person checks each new list against its PDF before its products appear in search and the export.
          ${s.pending_reviews.map((p) => `<a href="#/documents/${p.dca_no}">Review the ${esc(listName(p.dca_no, p.meeting_date))}</a>`).join(' · ')}</p></div></div>` : ''}
      <div class="banner ${s.health}" role="status"><span class="dot" aria-hidden="true"></span>
        <div><strong>${title}</strong><p>${esc(msg)}${last && s.health === 'attention' ? ` <a href="#/runs/${last.id}">See what happened</a>` : ''}</p></div></div>

      <ul class="facts">
        <li><span>Monthly lists collected</span><b>${num(t.documents)}</b></li>
        <li><span>Product approvals</span><b>${num(t.approvals)}</b></li>
        <li><span>Covering</span><b>${first ? `${monthYear(first.meeting_date)} – ${monthYear(latest?.meeting_date)}` : '–'}</b></li>
        <li><span>Latest list</span><b>${latest ? `<a href="#/documents/${latest.dca_no}">${esc(listName(latest.dca_no, latest.meeting_date))}</a>` : '–'}</b></li>
      </ul>

      ${detail ? `
      <section class="section"><header><div><h2>Latest list: ${esc(listName(detail.dca_no, detail.meeting_date))}</h2>
          <p>Approved at NPRA's meeting on ${day(detail.meeting_date)}: ${plural(detail.row_count, 'product')} in total.</p></div>
          <a href="#/documents/${detail.dca_no}">Open this list</a></header>
        <div class="chips">${detail.by_status.map((b) => `<a class="chip" href="#/approvals?dca=${detail.dca_no}&status=${b.status}"><b>${num(b.n)}</b>${esc(typeLabel(b.status).toLowerCase())}${b.n === 1 ? '' : 's'}</a>`).join('')}</div>
        ${newest?.rows.length ? `
        <h3 class="sub">Newly approved products</h3>
        <div class="tw"><table>
          <thead><tr><th>Product</th><th>Company</th><th>Category</th></tr></thead>
          <tbody>${newest.rows.map((r) => `<tr class="link" data-href="#/approvals?q=${encodeURIComponent(r.reg_no)}">
            <td><strong>${esc(r.product_name)}</strong></td><td>${esc(r.holder)}</td><td>${esc(categoryLabel(r.category))}</td></tr>`).join('')}</tbody>
        </table></div>
        <p class="more"><a href="#/approvals?dca=${detail.dca_no}&status=NEW_PRODUCT">See all ${num(newest.total)} new products in this list</a></p>` : ''}
      </section>` : ''}

      <section class="section"><header><div><h2>Recent checks</h2><p>Each check looks at NPRA's page and adds any list it hasn't seen.</p></div><a href="#/runs">All checks</a></header>
        ${checksTable(recent, { compact: true })}</section>
      </div>`;
  },

  async runs() {
    const runs = await api('api/runs');
    return `${head({ icon: 'clock', eyebrow: 'History', title: 'Checks', lede: 'Every time this tool looked at NPRA for new lists, automatically each morning or when someone pressed the button. Open a check to see what it did.' })}
      <div class="wrap page">${checksTable(runs)}</div>`;
  },

  async run(id) {
    const r = await api(`api/runs/${id}`);
    if (r.status === 'running') {
      const here = location.hash;
      setTimeout(() => { if (location.hash === here) render(); }, 2000);
    }
    const added = r.documents.filter((d) => d.status === 'ok');
    const failed = r.documents.filter((d) => d.status !== 'ok');
    return `
      ${head({ icon: 'clock', eyebrow: '<a href="#/runs">Checks</a> /', title: `Check from ${esc(when(r.started_at).replace(/^(Today|Yesterday)/, (m) => m.toLowerCase()))} ${resultBadge(r.status)}`,
        lede: r.status === 'running' ? 'In progress. This page updates by itself.' : esc(checkSummary(r)) })}
      <div class="wrap page">
      ${r.status === 'crashed' ? `<div class="errbox"><strong>This check stopped before finishing.</strong> It ${esc(friendlyError(r.error).replace(/^NPRA/, 'found NPRA'))} Nothing already collected was affected. The next check will try again.</div>` : ''}
      <div class="card"><dl class="kv">
        <dt>Started</dt><dd>${esc(when(r.started_at))} · ${esc(trigger(r.trigger).toLowerCase())}</dd>
        <dt>Took</dt><dd>${r.status === 'running' ? 'Still going' : took(r.duration_s)}</dd>
        <dt>Lists on NPRA's page</dt><dd>${num(r.links_found)}</dd>
        <dt>New lists added</dt><dd>${r.new_docs ? `${num(r.new_docs)} (${plural(r.rows_inserted, 'product')})` : r.status === 'running' ? '…' : 'None'}</dd>
        <dt>Problems</dt><dd>${r.failures ? plural(r.failures, "list couldn't be read", "lists couldn't be read") : r.status === 'crashed' ? 'Stopped early' : 'None'}</dd>
      </dl></div>
      ${added.length || failed.length ? `
      <section class="section"><header><div><h2>Lists handled in this check</h2></div></header>
        ${listsTable(r.documents)}</section>` : ''}
      <section class="section">
        ${tech(`Technical log (${r.logs.length} ${r.logs.length === 1 ? 'line' : 'lines'})`,
          r.logs.length ? techLog(r.logs, { open: r.status === 'crashed' }) : '<p class="note">No log was kept for this check (it ran before logging was added).</p>',
          r.status === 'running' || r.status === 'crashed')}
      </section></div>`;
  },

  async documents() {
    const docs = listIndex = await api('api/documents');
    return `${head({ icon: 'file', eyebrow: 'Source', title: 'Monthly lists', lede: 'One PDF from NPRA per approval meeting, newest first. Open a list to see its products.' })}
      <div class="wrap page">${listsTable(docs, { bars: true })}</div>`;
  },

  async document(dca) {
    const d = await api(`api/documents/${dca}`);
    const name = listName(d.dca_no, d.meeting_date);
    return `
      ${head({ icon: 'file', eyebrow: '<a href="#/documents">Monthly lists</a> /', title: esc(name),
        lede: `Approved at NPRA's meeting on ${day(d.meeting_date)} · ${plural(d.row_count, 'product')} · reference ${ref(d.dca_no)} · ${reviewBadge(d.review_status)}`,
        actions: `${d.pdf_available ? `<a class="btn btn-primary" href="files/${d.dca_no}.pdf" target="_blank" rel="noopener">Open the original PDF</a>` : ''}
          <a class="btn${d.pdf_available ? '' : ' btn-primary'}" href="${esc(d.url)}" target="_blank" rel="noopener">View on NPRA's website</a>
          <button class="btn" type="button" data-action="extract" data-dca="${d.dca_no}">Download again</button>` })}
      <div class="wrap page">
      ${d.status !== 'ok' ? `<div class="errbox"><strong>This list couldn't be read yet.</strong> ${esc(friendlyError(d.error))}</div>` : ''}
      ${d.status === 'ok' && d.review_status === 'pending' ? reviewPanel(d) : ''}
      ${d.review_status === 'rejected' ? `<div class="errbox"><strong>Rejected on ${esc(when(d.reviewed_at))}.</strong> ${esc(d.review_note || '')} Its products are left out of search and the export. Fix the cause, then use "Download again" to collect and review it again.</div>` : ''}
      ${d.review_status === 'approved' && d.reviewed_at ? `<p class="reviewed">Approved ${esc(when(d.reviewed_at).replace(/^(Today|Yesterday)/, (m) => m.toLowerCase()))}${d.review_note ? ` · "${esc(d.review_note)}"` : ''}</p>` : ''}
      <div class="grid2">
        <div class="card"><div class="bars"><h2>What's in this list</h2>${bars(d.by_status, 'status', typeLabel, (v) => TYPE_HELP[v] || '')}</div></div>
        <div class="card"><div class="bars"><h2>Top categories</h2>${bars(d.by_category.slice(0, 6), 'category', categoryLabel)}
          ${d.by_category.length > 6 ? `<p class="more">and ${plural(d.by_category.length - 6, 'more category', 'more categories')}</p>` : ''}</div></div>
      </div>
      <section class="section"><header><div><h2>Products in this list</h2><p>Click a product for its full details.</p></div></header>
        <div id="explorer" data-dca="${d.dca_no}"></div></section>
      <section class="section">${tech('Technical details', `<dl class="kv">
          <dt>NPRA reference</dt><dd>DCA${d.dca_no} (link text "${esc(d.label)}")</dd>
          <dt>Collected</dt><dd>${esc(when(d.processed_at))}${d.run_id ? ` in <a href="#/runs/${d.run_id}">this check</a>` : ''}</dd>
          <dt>Saved file</dt><dd class="mono">${esc(d.pdf_path || '–')}</dd>
          <dt>Fingerprint (SHA-256)</dt><dd class="mono">${esc(d.sha256 || '–')}</dd>
          <dt>Pages</dt><dd>${num(d.pages)}</dd></dl>`)}</section>
      </div>`;
  },

  async approvals() {
    const pending = (listIndex || []).filter((d) => d.status === 'ok' && d.review_status !== 'approved');
    return `${head({ icon: 'pill', eyebrow: 'All approved monthly lists', title: 'Products', lede: 'Every product from every reviewed list. Search by product name, company or registration number (it starts with MAL).' })}
      <div class="wrap page">
      ${pending.length ? `<p class="notice">${plural(pending.length, 'list is', 'lists are')} not included yet because ${pending.length === 1 ? 'it is' : 'they are'} waiting for review or rejected: ${pending.map((d) => `<a href="#/documents/${d.dca_no}">${esc(listName(d.dca_no, d.meeting_date))}</a>`).join(', ')}.</p>` : ''}
      <div id="explorer"></div></div>`;
  },

  async logs() {
    return `${head({ icon: 'alert', eyebrow: 'Health', title: 'Issues', lede: 'Problems this tool ran into while collecting lists, newest first. Most fix themselves on the next check.' })}
      <div class="wrap page">
        <div id="issues"><p class="empty">Loading…</p></div>
        <section class="section">${tech('Technical log (everything recorded)', '<div class="filters"><div class="seg" role="group" aria-label="Show"><button type="button" data-lv="" aria-pressed="true">Everything</button><button type="button" data-lv="problems" aria-pressed="false">Warnings and errors</button></div></div><div class="card" id="logs"><p class="empty">Loading…</p></div>')}</section>
        <section class="section">${tech('Background job output (data/monitor.log)', '<pre class="plain" id="sched">Loading…</pre><p class="note">The daily automatic check writes here, including problems that happen before the tool itself starts.</p>')}</section>
      </div>`;
  },
};

function checksTable(runs, { compact = false } = {}) {
  if (!runs.length) return '<div class="card"><p class="empty">No checks yet.</p></div>';
  return `<div class="tw"><table>
    <thead><tr><th>When</th>${compact ? '' : '<th>Started</th>'}<th>Result</th><th>What happened</th>${compact ? '' : '<th>Took</th>'}</tr></thead>
    <tbody>${runs.map((r) => `<tr class="link" data-href="#/runs/${r.id}">
      <td class="nw"><a href="#/runs/${r.id}">${esc(when(r.started_at))}</a></td>
      ${compact ? '' : `<td class="nw">${esc(trigger(r.trigger))}</td>`}
      <td>${resultBadge(r.status)}</td>
      <td>${esc(checkSummary(r))}${r.problems && r.status === 'ok' ? ` <span class="badge b-warn" title="Warnings recorded; open the check for details">${plural(r.problems, 'note')}</span>` : ''}</td>
      ${compact ? '' : `<td class="nw">${took(r.duration_s)}</td>`}</tr>`).join('')}</tbody></table></div>`;
}

function listsTable(docs, { bars: withBars = false } = {}) {
  const max = Math.max(1, ...docs.map((d) => d.row_count || 0));
  return `<div class="tw"><table>
    <thead><tr><th>List</th><th>Meeting date</th><th>Products</th><th>Status</th></tr></thead>
    <tbody>${docs.map((d) => `<tr class="link" data-href="#/documents/${d.dca_no}">
      <td class="nw"><a href="#/documents/${d.dca_no}">${esc(listName(d.dca_no, d.meeting_date))}</a> ${ref(d.dca_no)}</td>
      <td class="nw">${day(d.meeting_date)}</td>
      <td class="nw">${num(d.row_count)}${withBars ? `<span class="inbar" style="width:${Math.round((d.row_count || 0) / max * 90)}px"></span>` : ''}</td>
      <td>${d.status !== 'ok' ? `<span class="badge b-bad">Couldn't read</span><div class="err-line">${esc(friendlyError(d.error))}</div>`
        : reviewBadge(d.review_status)}</td></tr>`).join('')}</tbody></table></div>`;
}

function reviewBadge(st) {
  if (st === 'pending') return '<span class="badge b-warn">Needs review</span>';
  if (st === 'rejected') return '<span class="badge b-bad">Rejected</span>';
  return '<span class="badge b-ok">Approved</span>';
}

/** The review step for a newly collected list: warning signs, a sample to check
    against the PDF, and the decision. */
function reviewPanel(d) {
  const pdf = (page) => (d.pdf_available ? `<a href="files/${d.dca_no}.pdf#page=${page}" target="_blank" rel="noopener">page ${page}</a>` : `page ${page}`);
  return `<section class="review-panel" aria-labelledby="review-h">
    <h2 id="review-h">Review this list before it's used</h2>
    <p class="lead">Its products won't appear in search or the export until someone approves it. Open the PDF next to this page and check that the products below match.</p>
    ${d.review_flags.length
      ? `<h3>Look closely at</h3><ul class="flags">${d.review_flags.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>`
      : '<p class="ok-line">No warning signs were found, so a quick spot check is enough.</p>'}
    <h3>Check these against the PDF</h3>
    <div class="tw"><table>
      <thead><tr><th></th><th>Product</th><th>Registration no.</th><th>Type</th><th>Valid until</th><th>In the PDF</th></tr></thead>
      <tbody>${(d.review_sample || []).map((r) => `<tr>
        <td class="nw"><span class="badge ${r.why.startsWith('Unusual') ? 'b-warn' : 'b-mute'}">${esc(r.why)}</span></td>
        <td><strong>${esc(r.product_name)}</strong><div class="raw">${esc(r.holder)}</div></td>
        <td class="nw mono">${esc(r.reg_no)}</td><td>${esc(typeLabel(r.status))}</td>
        <td class="nw">${r.expiry_date ? day(r.expiry_date) : '<span class="raw">unreadable</span>'}</td>
        <td class="nw">Item ${r.row_no}, ${pdf(r.page)}</td></tr>`).join('')}</tbody></table></div>
    <form class="decide" data-dca="${d.dca_no}">
      <label for="review-note">Note <span class="raw">(required if you reject it)</span></label>
      <textarea id="review-note" name="note" rows="2" placeholder="e.g. Checked 6 products on pages 1, 11 and 32; all match."></textarea>
      <div class="decide-actions">
        <button class="btn btn-primary" type="button" data-review="approved">Approve: the products match the PDF</button>
        <button class="btn btn-danger" type="button" data-review="rejected">Reject: something doesn't match</button>
      </div>
    </form>
  </section>`;
}

async function submitReview(btn) {
  const form = btn.closest('form.decide');
  const decision = btn.dataset.review;
  const note = form.querySelector('textarea').value.trim();
  if (decision === 'rejected' && !note) { toast('Please add a note saying what didn\'t match.', 'error'); form.querySelector('textarea').focus(); return; }
  form.querySelectorAll('button').forEach((b) => { b.disabled = true; });
  try {
    const r = await fetch(`api/documents/${form.dataset.dca}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'npra-dashboard' },
      body: JSON.stringify({ decision, note }),
    });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || `${r.status} ${r.statusText}`);
    toast(decision === 'approved' ? 'Approved. Its products are now in search and the export.' : 'Rejected. It stays out of search until it is downloaded again and re-checked.');
    listIndex = null; facetsCache = null;
    render();
  } catch (e) {
    toast(e.message, 'error');
    form.querySelectorAll('button').forEach((b) => { b.disabled = false; });
  }
}

// ---------- product search (Products page, and inside a list) ----------
let facetsCache = null;
async function mountExplorer(el, params) {
  const fixedDca = el.dataset.dca ? Number(el.dataset.dca) : null;
  const facets = facetsCache || (facetsCache = await api('api/facets'));
  const st = { q: params.get('q') || '', dca: fixedDca || params.get('dca') || '', status: params.get('status') || '', category: params.get('category') || '', page: Number(params.get('page') || 1) };
  const opt = (list, cur, label) => list.map((f) => `<option value="${esc(f.value)}" ${String(f.value) === String(cur) ? 'selected' : ''}>${esc(label(f))}</option>`).join('');
  el.innerHTML = `
    <form class="filters" role="search">
      <label>Search<input type="search" name="q" value="${esc(st.q)}" placeholder="Product, company or MAL number"></label>
      ${fixedDca ? '' : `<label>Monthly list<select name="dca"><option value="">All lists</option>${opt(facets.documents, st.dca, (f) => listName(f.value, f.meeting_date))}</select></label>`}
      <label>Type of approval<select name="status"><option value="">Any type</option>${opt(facets.statuses, st.status, (f) => `${typeLabel(f.value)} (${num(f.n)})`)}</select></label>
      <label>Category<select name="category"><option value="">Any category</option>${opt(facets.categories, st.category, (f) => `${categoryLabel(f.value)} (${num(f.n)})`)}</select></label>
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
    const from = data.total ? (data.page - 1) * data.page_size + 1 : 0;
    const to = Math.min(data.total, data.page * data.page_size);
    const cols = fixedDca ? 6 : 7;
    results.innerHTML = `
      <div class="tw"><table>
        <thead><tr><th>Product</th><th>Type of approval</th><th>Company (holder)</th><th>Category</th><th>Registration no.</th>${fixedDca ? '' : '<th>List</th>'}<th>Valid until</th></tr></thead>
        <tbody>${data.rows.length ? data.rows.map((r) => `
          <tr class="link" data-row="${r.id}" aria-expanded="false">
            <td><strong>${esc(r.product_name)}</strong></td>
            <td><span class="badge ${r.status === 'NEW_PRODUCT' ? 'b-ok' : 'b-info'}">${esc(typeLabel(r.status))}</span></td>
            <td>${esc(r.holder)}</td><td>${esc(categoryLabel(r.category))}</td>
            <td class="nw mono">${esc(r.reg_no)}</td>
            ${fixedDca ? '' : `<td class="nw"><a href="#/documents/${r.dca_no}">${esc(listName(r.dca_no, (facets.documents.find((f) => f.value === r.dca_no) || {}).meeting_date))}</a></td>`}
            <td class="nw">${r.expiry_date ? day(r.expiry_date) : '–'}</td></tr>
          <tr hidden data-detail="${r.id}"><td class="detail" colspan="${cols}"><dl class="kv">
            <dt>Product</dt><dd>${esc(r.product_name)}</dd>
            <dt>Type of approval</dt><dd>${esc(typeLabel(r.status))}${TYPE_HELP[r.status] ? `: ${esc(TYPE_HELP[r.status].toLowerCase())}` : ''}</dd>
            <dt>Registration holder</dt><dd>${esc(r.holder)}</dd>
            <dt>Manufacturer</dt><dd>${esc(r.manufacturer)}</dd>
            <dt>Category</dt><dd>${esc(categoryLabel(r.category))}</dd>
            <dt>Registered</dt><dd>${r.register_date ? day(r.register_date) : '–'}, valid until ${r.expiry_date ? day(r.expiry_date) : '–'}</dd>
            <dt>Where it appears</dt><dd>Item ${r.row_no} on page ${r.page} of the ${fixedDca ? 'original PDF' : `<a href="#/documents/${r.dca_no}">original list</a>`}</dd>
            <dt>Exactly as written in the PDF</dt><dd class="raw">Status "${esc(r.status_raw)}" · category "${esc(r.category_raw)}" · dates "${esc(r.register_date_raw)}" to "${esc(r.expiry_date_raw)}"${r.ref_no ? ` · ref. ${esc(r.ref_no)}` : ''}</dd>
          </dl></td></tr>`).join('') : `<tr><td colspan="${cols}" class="empty">No products match. Try fewer words, or clear the filters.</td></tr>`}</tbody></table></div>
      <div class="pager"><span>${data.total ? `Showing ${num(from)}–${num(to)} of ${plural(data.total, 'product')}` : ''}</span>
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

// ---------- issues page ----------
async function mountIssues() {
  const box = document.getElementById('issues');
  try {
    const rows = await api('api/logs?level=problems&limit=200');
    box.innerHTML = rows.length ? `<div class="issues">${rows.map((l) => `
      <article class="issue ${l.level === 'WARNING' ? 'minor' : 'major'}">
        <div><strong>${l.level === 'WARNING' ? 'Note' : 'Problem'}: ${esc(friendlyError(l.message).replace(/^./, (c) => c.toUpperCase()))}</strong>
          <p>${esc(when(l.ts))} · <a href="#/runs/${l.run_id}">open that check</a></p></div>
        ${tech('Technical message', `<p class="mono raw">${esc(l.message)}</p>${l.traceback ? `<pre>${esc(l.traceback)}</pre>` : ''}`)}
      </article>`).join('')}</div>`
      : `<div class="banner healthy"><span class="dot" aria-hidden="true"></span><div><strong>No issues</strong><p>Every check so far has worked without problems.</p></div></div>`;
  } catch (e) { box.innerHTML = `<div class="errbox">${esc(e.message)}</div>`; }

  const logBox = document.getElementById('logs');
  const btns = [...document.querySelectorAll('[data-lv]')];
  let level = '';
  async function loadLog() {
    btns.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lv === level)));
    try {
      const rows = await api(`api/logs?limit=500${level ? `&level=${level}` : ''}`);
      logBox.innerHTML = techLog(rows, { showRun: true });
    } catch (e) { logBox.innerHTML = `<p class="empty">${esc(e.message)}</p>`; }
  }
  btns.forEach((b) => b.addEventListener('click', () => { level = b.dataset.lv; loadLog(); }));
  const sched = document.getElementById('sched');
  const loadSched = async () => {
    try { sched.textContent = (await api('api/scheduler-log?lines=200')) || '(nothing yet: the automatic check has not run on this computer)'; }
    catch (e) { sched.textContent = e.message; }
  };
  await Promise.all([loadLog(), loadSched()]);
}

// ---------- router ----------
async function render() {
  const { parts, params } = parseHash();
  const [section = 'overview', id] = parts;
  document.querySelectorAll('nav a').forEach((a) => {
    if (a.dataset.route === section) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  if (!listIndex) await loadLists();
  const view = id && section === 'runs' ? () => views.run(id) : id && section === 'documents' ? () => views.document(id) : views[section];
  if (!view) { main.innerHTML = '<div class="wrap page"><h1>Page not found</h1><p><a href="#/">Back to the overview</a></p></div>'; return; }
  try {
    main.innerHTML = await view();
  } catch (e) {
    main.innerHTML = `<div class="wrap page"><div class="errbox"><strong>This page couldn't load.</strong> Try again in a moment. ${tech('Technical message', `<p class="mono">${esc(e.message)}</p>`)}</div></div>`;
    return;
  }
  document.title = `${main.querySelector('h1')?.textContent.replace(/\s+/g, ' ').trim() || 'NPRA Monitor'} · NPRA Monitor`;
  const ex = document.getElementById('explorer');
  if (ex) await mountExplorer(ex, params);
  if (section === 'logs') await mountIssues();
  syncCheckButtons();
}

main.addEventListener('click', (e) => {
  const ex = e.target.closest('[data-action="extract"]');
  if (ex) { if (!ex.disabled) startCheck(ex); return; }
  const rv = e.target.closest('[data-review]');
  if (rv) { if (!rv.disabled) submitReview(rv); return; }
  const tr = e.target.closest('tr[data-href]');
  if (tr && !e.target.closest('a')) location.hash = tr.dataset.href;
});

async function scheduleNote() {
  try {
    const s = await api('api/summary');
    const sc = s.schedule;
    let text = 'Automatic checks are off on this computer';
    if (sc.installed && sc.readable) {
      const [h, m] = sc.time.split(':').map(Number);
      const t = new Date(2000, 0, 1, h, m).toLocaleTimeString('en-GB', { hour: 'numeric', minute: '2-digit', hour12: true }).toUpperCase();
      text = `Checks automatically every day at <b>${t}</b>`;
    }
    document.getElementById('schedule-note').innerHTML = text;
  } catch { /* shown on the page itself */ }
}

window.addEventListener('hashchange', () => { render(); main.focus({ preventScroll: true }); window.scrollTo(0, 0); });
render();
scheduleNote();
setInterval(scheduleNote, 60_000);
