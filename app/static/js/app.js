// App shell: navigation, routing, global search, sidebar status.
import {$, $$, api, esc, icon, rateLabel, closeLayer, toast} from './core.js';
import * as dashboard from './pages/dashboard.js';
import * as ask from './pages/ask.js';
import * as invoices from './pages/invoices.js';
import * as customers from './pages/customers.js';
import * as products from './pages/products.js';
import * as importer from './pages/import.js';
import * as bills from './pages/bills.js';
import * as returns from './pages/returns.js';
import * as reference from './pages/reference.js';
import * as settings from './pages/settings.js';

export const ctx = {
  meta: null, health: null, business: null, issues: 0,
  title(title, crumb = 'GST Saathi') { $('#pageTitle').textContent = title; $('#crumb').textContent = crumb; document.title = `${title} · GST Saathi`; },
  go(hash) { location.hash = hash; },
  async refresh() {
    const [b, d] = await Promise.all([api('/api/business').catch(() => null), api('/api/dashboard').catch(() => null)]);
    ctx.business = b;
    ctx.issues = d ? d.kpis.issues : 0;
    $('#bizName').textContent = b ? b.name : 'Set up your business';
    $('#bizGstin').textContent = b ? (b.gstin ? `GSTIN ${b.gstin}` : b.state) : '';
    renderNav();
  },
};

const NAV = [
  ['Workspace', [['dashboard', 'Dashboard', 'dashboard'], ['ask', 'Ask Saathi', 'chat']]],
  ['Business', [['invoices', 'Invoices', 'invoice'], ['bills', 'Check a bill', 'camera'], ['customers', 'Customers', 'users'], ['products', 'Products', 'box'], ['returns', 'GST returns', 'file']]],
  ['GST reference', [['rates', 'Rate explorer', 'book'], ['changes', 'What changed', 'clock'], ['calculator', 'Calculator', 'calc']]],
  ['Account', [['settings', 'Settings', 'gear']]],
];
function renderNav() {
  const cur = (location.hash.replace(/^#\/?/, '').split(/[/?]/)[0]) || 'dashboard';
  $('#nav').innerHTML = NAV.map(([g, items]) => `<div class="group">${g}</div>` + items.map(([k, label, ic]) =>
    `<a href="#/${k}" ${k === cur ? 'aria-current="page"' : ''}>${icon(ic)}<span>${label}</span>` +
    (k === 'dashboard' && ctx.issues ? `<span class="count" title="Compliance issues">${ctx.issues}</span>` : '') + '</a>').join('')).join('');
}

const ROUTES = [
  [/^$|^dashboard$/, () => dashboard.render],
  [/^ask$/, () => ask.render],
  [/^invoices$/, () => invoices.list],
  [/^invoices\/new$/, () => invoices.editor],
  [/^invoices\/(\d+)$/, () => invoices.view],
  [/^invoices\/(\d+)\/edit$/, () => invoices.editor],
  [/^customers(?:\/(\d+))?$/, () => customers.render],
  [/^products\/import$/, () => importer.render],
  [/^products(?:\/(\d+))?$/, () => products.render],
  [/^returns$/, () => returns.render],
  [/^bills$/, () => bills.render],
  [/^rates$/, () => reference.rates],
  [/^changes$/, () => reference.changes],
  [/^calculator$/, () => reference.calculator],
  [/^settings$/, () => settings.render],
];

async function route() {
  closeLayer();
  $('#sidebar').classList.remove('open');
  const raw = location.hash.replace(/^#\/?/, '');
  const [path, qs] = raw.split('?');
  const params = new URLSearchParams(qs || '');
  renderNav();
  const view = $('#view');
  for (const [re, get] of ROUTES) {
    const m = path.match(re);
    if (m) {
      view.innerHTML = '';
      try { await get()(view, {id: m[1] ? Number(m[1]) : null, params, ctx}); }
      catch (e) { view.innerHTML = `<div class="banner bad">${icon('alert')}<span>${esc(e.message)}</span></div>`; }
      window.scrollTo(0, 0);
      return;
    }
  }
  location.hash = '#/dashboard';
}

/* ---------- global search ---------- */
const si = $('#globalSearch'), sr = $('#searchResults');
let st, links = [], active = -1;
si.addEventListener('input', () => { clearTimeout(st); st = setTimeout(runSearch, 200); });
si.addEventListener('focus', () => { if (si.value.trim().length > 1) runSearch(); });
si.addEventListener('keydown', e => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    active = Math.max(0, Math.min(links.length - 1, active + (e.key === 'ArrowDown' ? 1 : -1)));
    links.forEach((a, i) => a.classList.toggle('active', i === active));
  } else if (e.key === 'Enter' && links[active]) { links[active].click(); }
  else if (e.key === 'Escape') { sr.hidden = true; si.blur(); }
});
document.addEventListener('click', e => { if (!e.target.closest('.search')) sr.hidden = true; });
document.addEventListener('keydown', e => {
  if (e.key === '/' && !e.target.closest('input,textarea,select')) { e.preventDefault(); si.focus(); }
});
async function runSearch() {
  const q = si.value.trim();
  if (q.length < 2) { sr.hidden = true; return; }
  const d = await api('/api/search?q=' + encodeURIComponent(q));
  const grp = (name, rows, fn) => rows.length ? `<div class="grp">${name}</div>` + rows.map(fn).join('') : '';
  const html = grp('Products', d.products, p => `<a href="#/products/${p.id}">${esc(p.name)}<span>${rateLabel(p.current_rate)} · HSN ${esc(p.hsn || '—')}</span></a>`) +
    grp('Customers', d.customers, c => `<a href="#/customers/${c.id}">${esc(c.name)}<span>${esc(c.gstin || c.state || '')}</span></a>`) +
    grp('Invoices', d.invoices, i => `<a href="#/invoices/${i.id}">${esc(i.number)} · ${esc(i.customer_name)}<span>₹${Number(i.total).toLocaleString('en-IN')}</span></a>`) +
    grp('Official GST entries', d.entries, e => `<a href="#/rates?q=${encodeURIComponent(e.hsn || q)}">${esc(e.description.slice(0, 70))}${e.description.length > 70 ? '…' : ''}<span>${rateLabel(e.gst_rate)} · HSN ${esc(e.hsn || '—')}</span></a>`) +
    `<div class="grp">Ask</div><a href="#/ask?q=${encodeURIComponent(q)}">${icon('chat')} Ask Saathi: “${esc(q)}”</a>`;
  sr.innerHTML = html; sr.hidden = false;
  links = $$('a', sr); active = -1;
  links.forEach(a => a.addEventListener('click', () => { sr.hidden = true; si.value = ''; }));
}

/* ---------- sidebar status ---------- */
async function loadStatus() {
  const [m, h] = await Promise.all([api('/api/meta'), api('/health')]);
  ctx.meta = m; ctx.health = h;
  const vm = (h.adapter || '').match(/[_-]v(\d)(\d)?(?:[_-]|$)/i);
  ctx.version = h.version || (vm ? `v${vm[1]}${vm[2] ? '.' + vm[2] : ''}` : 'v3');
  const model = h.model_loaded ? (h.adapter ? `GST Saathi ${ctx.version} (adapted)` : 'Base model') : h.model_loading ? 'Model loading… table answers meanwhile' : 'Table-only mode';
  if (h.model_loading) setTimeout(() => loadStatus().catch(() => {}), 20000);
  $('#sideFoot').innerHTML = `<div><span class="dot ${h.model_loaded ? '' : 'off'}"></span><b>${esc(model)}</b></div>` +
    `<div style="margin-top:4px">${m.entries.toLocaleString('en-IN')} official entries · rates in force on ${esc(m.as_of)}</div>`;
}

/* ---------- sign-in (only when the server has a password set) ---------- */
function signIn() {
  if ($('#signin')) return;
  const el = document.createElement('div');
  el.id = 'signin'; el.className = 'signin';
  el.innerHTML = `<form class="card" id="signinForm"><div class="brand"><div class="logo">₹</div><div><b>GST Saathi</b><span>GST workspace</span></div></div>
    <h1>Sign in</h1><p class="muted">This workspace is private. Enter the password set by its owner.</p>
    <label class="field"><span>Password</span><input class="input" type="password" name="password" autocomplete="current-password" required autofocus></label>
    <div class="hint bad" id="signinErr" role="alert"></div><button class="btn primary">Sign in</button></form>`;
  document.body.append(el);
  $('#signinForm').onsubmit = async ev => {
    ev.preventDefault();
    try { await api('/api/login', {method: 'POST', body: {password: ev.target.password.value}}); location.reload(); }
    catch (e) { $('#signinErr').textContent = e.message; ev.target.password.select(); }
  };
}
window.addEventListener('saathi:signin', signIn);
window.addEventListener('offline', () => toast('You are offline. The workspace needs a connection to save or load data.'));

async function start() {
  const s = await api('/api/session').catch(() => ({signed_in: true}));
  if (!s.signed_in) return signIn();
  ctx.auth = s.auth_required;
  $('#menuBtn').onclick = () => $('#sidebar').classList.toggle('open');
  window.addEventListener('hashchange', route);
  loadStatus().catch(() => { $('#sideFoot').textContent = 'Status unavailable'; });
  ctx.refresh().then(route);
}
start();
if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
