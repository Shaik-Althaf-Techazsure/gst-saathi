import {$, api, esc, icon, toast, confirmBox, rateTag, fmtDate} from '../core.js';

export async function render(view, {ctx}) {
  ctx.title('Settings', 'Account');
  const [b, h, fb] = await Promise.all([api('/api/business'), api('/health'), api('/api/feedback?limit=8')]);
  const c = fb.counts;
  const fbRows = fb.items.map(f => `<tr><td><span class="clamp">${esc(f.question)}</span><div class="sub">${f.verdict === 'correct' ? 'marked right' : 'reported wrong'} · ${fmtDate(f.created_at.slice(0, 10))}</div></td>`
    + `<td>${f.correct_entry ? `${rateTag(f.correct_entry.gst_rate)} <span class="sub">HSN ${esc(f.correct_entry.hsn || '—')}</span>` : '<span class="sub">no entry picked</span>'}</td></tr>`).join('');
  const opts = Object.entries(b.states).map(([k, v]) => `<option value="${k}" ${b.state_code === k ? 'selected' : ''}>${k} · ${esc(v)}</option>`).join('');
  view.innerHTML = `<div class="page-head"><div><h1>Settings</h1><p>Your business profile appears on invoices and decides intra- or inter-state supply.</p></div></div>
  <div class="grid g-21"><div class="card"><div class="card-h"><h2>Business profile</h2></div><div class="card-b"><form id="bf" class="form-grid">
      <label class="field full"><span>Business name</span><input class="input" name="name" required minlength="2" value="${esc(b.name)}"></label>
      <label class="field"><span>GSTIN</span><input class="input num" name="gstin" maxlength="15" value="${esc(b.gstin || '')}" style="text-transform:uppercase"><div class="hint" id="bgh"></div></label>
      <label class="field"><span>State</span><select class="input" name="state_code">${opts}</select></label>
      <label class="field full"><span>Address</span><input class="input" name="address" value="${esc(b.address || '')}"></label>
      <label class="field"><span>Phone</span><input class="input" name="phone" value="${esc(b.phone || '')}"></label>
      <label class="field"><span>Email</span><input class="input" name="email" type="email" value="${esc(b.email || '')}"></label>
      <label class="field"><span>Invoice prefix</span><input class="input" name="invoice_prefix" value="${esc(b.invoice_prefix)}" pattern="[A-Za-z0-9-]+" maxlength="10"><div class="hint">Numbers look like ${esc(b.invoice_prefix)}/2026-27/0001 (financial-year series).</div></label>
      <div class="full row"><button class="btn primary">Save profile</button></div></form></div></div>
    <div class="stack"><div class="card"><div class="card-h"><h2>Assistant</h2></div><div class="card-b"><dl class="kv">
      <dt>Status</dt><dd><span class="dot ${h.model_loaded ? '' : 'off'}"></span>${h.model_loaded ? 'Model loaded' : 'Table-only mode'}</dd>
      <dt>Base model</dt><dd>${esc(h.model || '—')}</dd><dt>Adapter</dt><dd>${esc(h.adapter || '—')}</dd>
      <dt>Grounding</dt><dd>${h.grounded ? 'Answers from the 5 closest official entries' : 'Off'}</dd><dt>Languages</dt><dd>${h.pipeline === 'v3' ? 'English, Hinglish + 12 Indian scripts (English search query written by the model)' : 'English and Hinglish search'}</dd><dt>Rate table</dt><dd>${h.entries.toLocaleString('en-IN')} entries</dd></dl></div></div>
      <div class="card"><div class="card-h"><h2>Answer reports</h2><a class="btn sm" href="/api/feedback/export" ${c.trainable ? '' : 'aria-disabled="true" style="pointer-events:none;opacity:.5"'}>${icon('download')}Training rows</a></div>
        <div class="card-b" style="padding-bottom:4px"><p class="muted" style="margin-top:0">${c.n ? `${c.correct} marked right, ${c.wrong} reported wrong; ${c.trainable} with the right official entry become training rows (answers generated from the table). <code>scripts/feedback_to_adaption.py</code> sends them to Adaption for the next model.` : 'Mark answers on Ask Saathi as right, or report a wrong one with the right official entry. Those reports become training data for the next model.'}</p></div>
        ${fbRows ? `<table class="t"><tbody>${fbRows}</tbody></table>` : ''}</div>
      <div class="card"><div class="card-h"><h2>Data</h2></div><div class="card-b"><p class="muted" style="margin-top:0">Download a copy of this workspace (one SQLite file) to keep, or to move to another machine. Resetting restores the sample business, customers, products and invoices and replaces everything here.</p>
        <div class="row" style="gap:8px;flex-wrap:wrap"><a class="btn" href="/api/backup">${icon('download')}Download backup</a><button class="btn danger" id="reset">${icon('refresh')}Reset to demo workspace</button>${ctx.auth ? `<button class="btn ghost" id="signout">Sign out</button>` : ''}</div></div></div></div></div>`;
  const so = $('#signout');
  if (so) so.onclick = async () => { await api('/api/logout', {method: 'POST'}); location.reload(); };
  const f = $('#bf');
  f.gstin.oninput = async () => {
    const g = f.gstin.value.trim().toUpperCase();
    if (g.length !== 15) { $('#bgh').textContent = ''; return; }
    const r = await api('/api/gstin/' + encodeURIComponent(g));
    $('#bgh').className = 'hint ' + (r.valid ? 'ok' : 'bad');
    $('#bgh').textContent = r.valid ? `✓ Valid · ${r.state}` : '✗ Not a valid GSTIN';
    if (r.valid) f.state_code.value = r.state_code;
  };
  f.onsubmit = async e => {
    e.preventDefault();
    try {
      await api('/api/business', {method: 'PUT', body: {name: f.name.value.trim(), gstin: f.gstin.value.trim().toUpperCase() || null, state_code: f.state_code.value,
        address: f.address.value.trim() || null, phone: f.phone.value.trim() || null, email: f.email.value.trim() || null, invoice_prefix: f.invoice_prefix.value.trim() || 'INV'}});
      toast('Business profile saved'); ctx.refresh();
    } catch (err) { toast(err.message, 'bad'); }
  };
  $('#reset').onclick = async () => {
    if (!await confirmBox({title: 'Reset to the demo workspace?', text: 'All customers, products, invoices and questions in this workspace will be replaced by the sample data.', ok: 'Reset', danger: true})) return;
    await api('/api/demo/reset', {method: 'POST'}); toast('Demo workspace restored'); await ctx.refresh(); location.hash = '#/dashboard';
  };
}
