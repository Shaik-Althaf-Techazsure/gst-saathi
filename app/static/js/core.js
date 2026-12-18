// Shared helpers and UI components for the GST Saathi workspace.

export const $ = (s, root = document) => root.querySelector(s);
export const $$ = (s, root = document) => [...root.querySelectorAll(s)];
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
export const rateLabel = r => r === null || r === undefined || r === '' ? '—' : (Number(r) === 0 ? 'Nil' : `${Number(r)}%`);
export const rateTag = r => `<span class="rate ${Number(r) === 0 ? 'r0' : Number(r) >= 40 ? 'r40' : ''}">${rateLabel(r)}</span>`;
export const inr = (n, dp = 2) => '₹' + Number(n || 0).toLocaleString('en-IN', {minimumFractionDigits: dp, maximumFractionDigits: dp});
export const inrShort = n => {
  n = Number(n || 0);
  if (Math.abs(n) >= 1e7) return '₹' + (n / 1e7).toFixed(2) + ' Cr';
  if (Math.abs(n) >= 1e5) return '₹' + (n / 1e5).toFixed(2) + ' L';
  return inr(n, 0);
};
export const fmtDate = d => d ? new Date(d + (d.length === 10 ? 'T00:00:00' : '')).toLocaleDateString('en-IN', {day: 'numeric', month: 'short', year: 'numeric'}) : '—';
export const today = () => new Date().toISOString().slice(0, 10);

export async function api(path, opts = {}) {
  const init = {...opts};
  if (opts.body && typeof opts.body !== 'string') {
    init.body = JSON.stringify(opts.body);
    init.headers = {'Content-Type': 'application/json', ...(opts.headers || {})};
  }
  const r = await fetch(path, init);
  if (r.status === 401 && path !== '/api/login') window.dispatchEvent(new Event('saathi:signin'));
  if (r.status === 204) return null;
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    let msg = d.detail || `Request failed (${r.status})`;
    if (Array.isArray(msg)) msg = msg.map(e => (e.msg || '').replace(/^Value error, /, '')).join('; ');
    throw new Error(msg);
  }
  return d;
}

const P = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>',
  invoice: '<path d="M6 2h9l5 5v15l-3-2-3 2-3-2-3 2-2-1.3V2Z"/><path d="M9 9h6M9 13h6M9 17h3"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6.5 6.5 0 0 1 3.5 6"/>',
  box: '<path d="m3 7 9-4 9 4-9 4-9-4Z"/><path d="M3 7v10l9 4 9-4V7M12 11v10"/>',
  book: '<path d="M4 4.5A2.5 2.5 0 0 1 6.5 2H20v17H6.5A2.5 2.5 0 0 0 4 21.5v-17Z"/><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  calc: '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M8 6h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15v3M8 18h4"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  alert: '<path d="M12 3 2 20h20L12 3Z"/><path d="M12 10v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  print: '<path d="M6 9V2h12v7"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M6 14h12v8H6z"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4"/>',
  send: '<path d="M22 2 11 13M22 2l-7 20-4-9-9-4 20-7Z"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
  share: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/>',
  shield: '<path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Z"/><path d="m9 12 2 2 4-4"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15"/>',
  upload: '<path d="M12 15V3M7 8l5-5 5 5"/><path d="M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13.5" r="3.5"/>',
  scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M8 9h8M8 12h8M8 15h5"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
};
export const icon = (name, cls = '') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ''}</svg>`;

export function toast(msg, kind = 'ok') {
  const el = document.createElement('div');
  el.className = `toast ${kind === 'bad' ? 'bad' : ''}`;
  el.innerHTML = `${icon(kind === 'bad' ? 'alert' : 'check')}<span>${esc(msg)}</span>`;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

let openLayer = null;
export function closeLayer() {
  if (openLayer) { openLayer.forEach(n => n.remove()); openLayer = null; document.removeEventListener('keydown', escClose); }
}
function escClose(e) { if (e.key === 'Escape') closeLayer(); }

export function drawer({title, body, footer = '', onMount}) {
  closeLayer();
  const ov = document.createElement('div'); ov.className = 'overlay'; ov.onclick = closeLayer;
  const dr = document.createElement('section'); dr.className = 'drawer'; dr.setAttribute('role', 'dialog'); dr.setAttribute('aria-label', title);
  dr.innerHTML = `<div class="drawer-h"><h2>${esc(title)}</h2><button class="icon-btn" data-close aria-label="Close">${icon('x')}</button></div>` +
    `<div class="drawer-b">${body}</div>${footer ? `<div class="drawer-f">${footer}</div>` : ''}`;
  document.body.append(ov, dr);
  openLayer = [ov, dr];
  dr.querySelector('[data-close]').onclick = closeLayer;
  document.addEventListener('keydown', escClose);
  onMount && onMount(dr);
  setTimeout(() => (dr.querySelector('input,select,textarea') || dr).focus?.(), 30);
  return dr;
}

export function confirmBox({title, text, ok = 'Confirm', danger = false}) {
  return new Promise(resolve => {
    closeLayer();
    const ov = document.createElement('div'); ov.className = 'overlay';
    const m = document.createElement('div'); m.className = 'modal'; m.setAttribute('role', 'alertdialog');
    m.innerHTML = `<h2>${esc(title)}</h2><p>${esc(text)}</p><div class="row"><button class="btn" data-no>Cancel</button><button class="btn ${danger ? 'danger' : 'primary'}" data-yes>${esc(ok)}</button></div>`;
    document.body.append(ov, m);
    openLayer = [ov, m];
    const done = v => { closeLayer(); resolve(v); };
    ov.onclick = () => done(false);
    m.querySelector('[data-no]').onclick = () => done(false);
    m.querySelector('[data-yes]').onclick = () => done(true);
    m.querySelector('[data-yes]').focus();
  });
}

export const empty = (ic, title, text, action = '') =>
  `<div class="empty">${icon(ic)}<h3>${esc(title)}</h3><p>${esc(text)}</p>${action}</div>`;
export const skeleton = (n = 4) => `<div class="card card-b stack">${Array.from({length: n}, () => '<div class="skeleton"></div>').join('')}</div>`;

export function statusBadge(s) {
  const cls = {paid: 'ok', issued: 'brand', draft: '', cancelled: 'bad'}[s] ?? '';
  return `<span class="badge status-pill ${cls}">${esc(s)}</span>`;
}

export function complianceBadge(p) {
  if (p.compliance === 'ok') return `<span class="badge ok">${icon('check')}In sync with law</span>`;
  if (p.compliance === 'rate_changed') return `<span class="badge bad">${icon('alert')}Rate changed</span>`;
  return `<span class="badge warn">${icon('link')}Not mapped</span>`;
}

export function entryCard(e, extra = '') {
  if (!e) return '';
  return `<div class="entry-card"><div class="top">${rateTag(e.gst_rate)}<b>HSN ${esc(e.hsn || '—')}</b>` +
    `${e.changed ? '<span class="badge warn">Changed 2026</span>' : ''}<span class="badge ok" style="margin-left:auto">${icon('shield')}Official entry</span></div>` +
    `<div>${esc(e.description)}</div><div class="small muted">${esc(e.schedule_label)}, S. No. ${esc(e.sno)} · Notification ${esc(e.source)} · in force from ${esc(e.effective_label)}</div>` +
    (e.change_note ? `<div class="small" style="color:var(--warn);margin-top:4px">${esc(e.change_note)}</div>` : '') + extra + '</div>';
}

// Search the official table and pick an entry. Calls onPick(entry).
export function entryPicker(root, {initial = '', selected = null, onPick}) {
  root.innerHTML = `<input class="input" data-q placeholder="Search the official rate table: product name or HSN" value="${esc(initial)}">` +
    `<div data-sel>${selected ? entryCard(selected) : ''}</div><div class="picker-list" data-list hidden></div>`;
  const qi = $('[data-q]', root), list = $('[data-list]', root), sel = $('[data-sel]', root);
  let t, items = [];
  const run = async () => {
    const q = qi.value.trim();
    if (q.length < 2) { list.hidden = true; return; }
    const d = await api('/api/rates?' + new URLSearchParams({q, limit: 8}));
    items = d.items;
    list.hidden = !items.length;
    list.innerHTML = items.map((e, i) => `<button type="button" data-i="${i}">${rateTag(e.gst_rate)}<span><span class="clamp">${esc(e.description)}</span><span class="sub">HSN ${esc(e.hsn || '—')} · ${esc(e.schedule_label)} S. No. ${esc(e.sno)}${e.changed ? ' · changed 2026' : ''}</span></span></button>`).join('');
    $$('button', list).forEach(b => b.onclick = () => {
      const e = items[Number(b.dataset.i)];
      sel.innerHTML = entryCard(e);
      list.hidden = true;
      onPick(e);
    });
  };
  qi.oninput = () => { clearTimeout(t); t = setTimeout(run, 220); };
  if (initial && !selected) run();
}

// Indian-system amount in words (rupees and paise).
export function amountInWords(n) {
  const ones = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
  const tens = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
  const two = x => x < 20 ? ones[x] : tens[Math.floor(x / 10)] + (x % 10 ? ' ' + ones[x % 10] : '');
  const three = x => (x >= 100 ? ones[Math.floor(x / 100)] + ' Hundred' + (x % 100 ? ' ' : '') : '') + (x % 100 ? two(x % 100) : '');
  const words = x => {
    if (x === 0) return 'Zero';
    const parts = [];
    const cr = Math.floor(x / 1e7); x %= 1e7;
    const lk = Math.floor(x / 1e5); x %= 1e5;
    const th = Math.floor(x / 1e3); x %= 1e3;
    if (cr) parts.push(words(cr) + ' Crore');
    if (lk) parts.push(two(lk) + ' Lakh');
    if (th) parts.push(two(th) + ' Thousand');
    if (x) parts.push(three(x));
    return parts.join(' ');
  };
  const r = Math.floor(Number(n)), p = Math.round((Number(n) - r) * 100);
  return `Rupees ${words(r)}${p ? ` and ${two(p)} Paise` : ''} Only`;
}

// Column chart (one series) with hover tooltips. rows: [{label, value, tip}]
export function columnChart(rows, {height = 220, fmt = inrShort} = {}) {
  const W = 640, H = height, L = 56, R = 12, T = 14, B = 28;
  const max = Math.max(1, ...rows.map(r => r.value));
  const step = niceStep(max / 4), top = Math.ceil(max / step) * step;
  const band = (W - L - R) / rows.length, bw = Math.min(24, band * 0.5);
  const y = v => T + (H - T - B) * (1 - v / top);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Column chart">`;
  for (let v = 0; v <= top + 1e-9; v += step) svg += `<line class="gridline" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="tick" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`;
  rows.forEach((r, i) => {
    const cx = L + band * i + band / 2, h = Math.max(0, y(0) - y(r.value)), x = cx - bw / 2, yy = y(r.value), rad = Math.min(4, h);
    const path = h > 0 ? `M${x},${y(0)} V${yy + rad} Q${x},${yy} ${x + rad},${yy} H${x + bw - rad} Q${x + bw},${yy} ${x + bw},${yy + rad} V${y(0)} Z` : '';
    svg += `<g class="col" data-i="${i}"><rect class="hit" x="${L + band * i}" y="${T}" width="${band}" height="${H - T - B}"/>` +
      (path ? `<path class="bar" d="${path}"/>` : '') + `<text class="tick" x="${cx}" y="${H - 8}" text-anchor="middle">${esc(r.label)}</text></g>`;
  });
  svg += '</svg>';
  const wrap = document.createElement('div'); wrap.className = 'chart'; wrap.innerHTML = svg + '<div class="tip" hidden></div>';
  const tip = $('.tip', wrap);
  $$('g.col', wrap).forEach(g => {
    g.onmouseenter = () => {
      const r = rows[Number(g.dataset.i)], box = g.getBoundingClientRect(), wb = wrap.getBoundingClientRect();
      const bar = $('.bar', g)?.getBoundingClientRect();
      tip.innerHTML = r.tip; tip.hidden = false;
      tip.style.left = (box.left - wb.left + box.width / 2) + 'px';
      tip.style.top = ((bar ? bar.top : box.bottom - 30) - wb.top) + 'px';
    };
    g.onmouseleave = () => { tip.hidden = true; };
  });
  return wrap;
}
function niceStep(x) {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(x, 1)))), m = x / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
}

export function waLink(text) { return `https://wa.me/?text=${encodeURIComponent(text)}`; }
