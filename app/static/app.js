const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const fmt = r => r === null || r === undefined ? '—' : (Number(r) === 0 ? 'Nil' : `${Number(r)}%`);
const inr = n => '₹' + Number(n).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || `Request failed (${r.status})`);
  return d;
};

/* ---------- tabs (hash-routed) ---------- */
const tabs = [...document.querySelectorAll('nav [data-tab]')];
function show(name) {
  if (!document.getElementById(name)) name = 'ask';
  tabs.forEach(b => b.setAttribute('aria-selected', b.dataset.tab === name));
  document.querySelectorAll('section[role=tabpanel]').forEach(s => s.hidden = s.id !== name);
  if (name === 'browse' && !browseLoaded) loadBrowse();
  if (name === 'changes' && !changesLoaded) loadChanges();
}
tabs.forEach(b => b.onclick = () => { location.hash = b.dataset.tab; });
window.addEventListener('hashchange', () => show(location.hash.slice(1)));

/* ---------- meta ---------- */
let modelName = 'the model';
api('/api/meta').then(m => {
  modelName = m.model.adapter ? 'the GST Saathi adapted model' : (m.model.loaded ? 'the base model (not adapted)' : 'the model');
  $('#asof').textContent = `${m.entries.toLocaleString('en-IN')} official entries · rates in force on ${m.as_of}` +
    (m.model.loaded ? '' : ' · table-only mode');
}).catch(() => {});

/* ---------- ask ---------- */
const q = $('#q'), askBtn = $('#askBtn'), out = $('#answer');
document.querySelectorAll('#examples .chip').forEach(c => c.onclick = () => { q.value = c.textContent; $('#askForm').requestSubmit(); });

function entryLine(e) {
  return `<tr><td class="r">${fmt(e.gst_rate)}</td><td>${esc(e.hsn)}</td><td>${esc(e.description)}` +
    (e.change_note ? `<br><small>${esc(e.change_note)}</small>` : '') +
    `</td><td>${esc(e.schedule_label)}, S. No. ${esc(e.sno)}<br><span class="muted">${esc(e.source)}</span></td>` +
    `<td><button data-rate="${e.gst_rate}" class="use">Calculate</button></td></tr>`;
}
function matchesTable(list, title) {
  if (!list || !list.length) return '';
  return `<div class="card"><h2>${title}</h2><div class="tablewrap"><table class="rates"><thead><tr><th>GST</th><th>HSN</th><th>Description</th><th>Source</th><th></th></tr></thead><tbody>${list.map(entryLine).join('')}</tbody></table></div></div>`;
}
function bindUse(root) {
  root.querySelectorAll('button.use').forEach(b => b.onclick = () => { $('#crate').value = String(Number(b.dataset.rate)); location.hash = 'calc'; });
}

function renderAnswer(d) {
  let html = '';
  const e = d.verified_entry || d.suggested_entry;
  if (d.status === 'table_only') {
    if (e) html += `<div class="card"><div class="answer-head"><span class="big">${fmt(e.gst_rate)}</span><span class="badge ok">From the official table</span></div>` +
      `<div class="split">${splitLine(e)}</div><p>${esc(e.description)}</p><div class="meta">${esc(e.schedule_label)}, S. No. ${esc(e.sno)} · Notification ${esc(e.source)} · in force from ${esc(e.effective_label)}</div></div>`;
  } else {
    const badge = {
      verified: `<span class="badge ok">✓ Verified against Notification ${esc(d.verified_entry?.source)}</span>`,
      mismatch: `<span class="badge bad">Official table says ${fmt(d.suggested_entry?.gst_rate)}</span>`,
      unverified: `<span class="badge warn">Could not verify. Check the entries below</span>`,
    }[d.status];
    const rate = d.status === 'mismatch' ? d.suggested_entry.gst_rate : d.model_rate;
    html += `<div class="card"><div class="answer-head"><span class="big">${fmt(rate)}</span>${badge}</div>`;
    if (d.verified_entry) html += `<div class="split">${splitLine(d.verified_entry)}</div>`;
    if (d.status === 'mismatch') html += `<div class="mismatch">The model said ${fmt(d.model_rate)}, but the closest official entry, “${esc(d.suggested_entry.description)}” (HSN ${esc(d.suggested_entry.hsn)}), is ${fmt(d.suggested_entry.gst_rate)}. Showing the official rate.</div>`;
    html += `<pre class="model">${esc(d.answer)}</pre>`;
    html += `<div class="actions"><button id="copy">Copy</button><a target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(shareText(d, rate))}">Share on WhatsApp</a>` +
      `<button class="use" data-rate="${rate ?? 0}">Calculate with ${fmt(rate)}</button></div>` +
      `<div class="meta">Answered by ${modelName} in ${d.seconds}s, then checked against the official table.</div></div>`;
  }
  html += matchesTable(d.matches, 'Closest official entries');
  out.innerHTML = html || '<div class="card">No matching entry found. Try the product name or its HSN code.</div>';
  bindUse(out);
  const cp = $('#copy');
  if (cp) cp.onclick = () => navigator.clipboard.writeText(shareText(d, d.model_rate)).then(() => cp.textContent = 'Copied');
}
function splitLine(e) {
  if (!e || Number(e.gst_rate) === 0) return '<span>Exempt from GST</span>';
  return `<span>Within state: <b>CGST ${fmt(e.cgst_rate)} + SGST ${fmt(e.sgst_rate)}</b></span><span>Other state: <b>IGST ${fmt(e.igst_rate)}</b></span><span>HSN <b>${esc(e.hsn)}</b></span>`;
}
function shareText(d, rate) {
  const e = d.verified_entry || d.suggested_entry;
  return `${d.question}\nGST: ${fmt(rate)}` + (e ? ` (HSN ${e.hsn}, Notification ${e.source})` : '') + `\nvia GST Saathi`;
}

$('#askForm').onsubmit = async ev => {
  ev.preventDefault();
  askBtn.disabled = true;
  out.innerHTML = '<div class="card muted">Checking the rate…</div>';
  try {
    renderAnswer(await api('/api/ask', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question: q.value.trim()})}));
  } catch (e) { out.innerHTML = `<div class="card">${esc(e.message)}</div>`; }
  askBtn.disabled = false;
};

/* voice input (Web Speech API; Chrome/Edge/Android) */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const mic = $('#mic');
if (!SR) { mic.hidden = true; $('#lang').hidden = true; }
else mic.onclick = () => {
  const rec = new SR();
  rec.lang = $('#lang').value; rec.interimResults = false; rec.maxAlternatives = 1;
  mic.classList.add('listening');
  rec.onresult = e => { q.value = e.results[0][0].transcript; $('#askForm').requestSubmit(); };
  rec.onend = () => mic.classList.remove('listening');
  rec.onerror = () => mic.classList.remove('listening');
  rec.start();
};

/* ---------- browse ---------- */
let browseLoaded = false, bOffset = 0, bRate = null, bTimer;
const LIMIT = 25, RATES = [null, 0, 0.25, 1.5, 3, 5, 18, 40];
$('#rateSeg').innerHTML = RATES.map(r => `<button data-r="${r}" aria-pressed="${r === null}">${r === null ? 'All' : fmt(r)}</button>`).join('');
$('#rateSeg').querySelectorAll('button').forEach(b => b.onclick = () => {
  bRate = b.dataset.r === 'null' ? null : Number(b.dataset.r);
  $('#rateSeg').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
  bOffset = 0; loadBrowse();
});
$('#bq').oninput = () => { clearTimeout(bTimer); bTimer = setTimeout(() => { bOffset = 0; loadBrowse(); }, 250); };
$('#bchanged').onchange = () => { bOffset = 0; loadBrowse(); };
$('#prev').onclick = () => { bOffset = Math.max(0, bOffset - LIMIT); loadBrowse(); };
$('#next').onclick = () => { bOffset += LIMIT; loadBrowse(); };
async function loadBrowse() {
  browseLoaded = true;
  const p = new URLSearchParams({q: $('#bq').value, limit: LIMIT, offset: bOffset});
  if (bRate !== null) p.set('rate', bRate);
  if ($('#bchanged').checked) p.set('changed', 'true');
  const d = await api('/api/rates?' + p);
  $('#bcount').textContent = d.total ? `Showing ${d.offset + 1}–${Math.min(d.offset + d.limit, d.total)} of ${d.total} entries` : 'No entries match.';
  $('#brows').innerHTML = d.items.map(entryLine).join('');
  bindUse($('#brows'));
  $('#prev').disabled = d.offset === 0;
  $('#next').disabled = d.offset + d.limit >= d.total;
}

/* ---------- changes ---------- */
let changesLoaded = false;
async function loadChanges() {
  changesLoaded = true;
  const groups = await api('/api/changes');
  $('#timeline').innerHTML = groups.map(g => `<li><h3>${esc(g.effective_label)}</h3><div class="n">Notification ${esc(g.notification)}</div>` +
    (g.overhaul ? `<p>GST 2.0: the old multi-slab structure was replaced. Entries now in force from this date:</p><div class="counts">${Object.entries(g.counts).map(([k, v]) => `<span><b>${esc(k)}</b> · ${v}</span>`).join('')}</div>`
      : `<ul>${g.items.map(e => `<li><b>${esc(e.description.slice(0, 90))}${e.description.length > 90 ? '…' : ''}</b> (HSN ${esc(e.hsn)}): now ${fmt(e.gst_rate)}. ${esc(e.change_note)}</li>`).join('')}</ul>`) + '</li>').join('');
}

/* ---------- calculator ---------- */
$('#calcForm').onsubmit = async ev => {
  ev.preventDefault();
  const body = {amount: Number($('#camount').value), rate: Number($('#crate').value),
    inclusive: document.querySelector('input[name=inc]:checked').value === '1',
    supply: document.querySelector('input[name=sup]:checked').value};
  try {
    const d = await api('/api/calc', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const cells = [['Taxable value', d.taxable_value], ...(d.supply === 'inter' ? [['IGST ' + fmt(d.gst_rate), d.igst]] : [['CGST ' + fmt(d.gst_rate / 2), d.cgst], ['SGST ' + fmt(d.gst_rate / 2), d.sgst]]), ['Total GST', d.total_tax], ['Invoice total', d.invoice_total]];
    $('#calcOut').innerHTML = `<div class="calc-out">${cells.map(([k, v]) => `<div><span>${esc(k)}</span><b>${inr(v)}</b></div>`).join('')}</div>`;
  } catch (e) { $('#calcOut').innerHTML = `<div class="card">${esc(e.message)}</div>`; }
};

show(location.hash.slice(1) || 'ask');
