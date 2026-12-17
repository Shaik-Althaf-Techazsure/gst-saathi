import {$, $$, api, esc, icon, inr, fmtDate, statusBadge, drawer, closeLayer, confirmBox, toast, empty, skeleton} from '../core.js';

let search = '';

export async function render(view, {id, ctx}) {
  ctx.title('Customers', 'Business');
  view.innerHTML = `<div class="page-head"><div><h1>Customers</h1><p>Place of supply comes from the customer's GSTIN, so every invoice gets CGST + SGST or IGST right.</p></div>
    <div class="actions"><button class="btn primary" id="addC">${icon('plus')}Add customer</button></div></div>
    <div class="card"><div class="toolbar"><input class="input" id="cq" placeholder="Search name, GSTIN or phone" value="${esc(search)}"><span class="muted small" id="ccount" style="margin-left:auto"></span></div><div id="clist">${skeleton(5)}</div></div>`;
  const load = async () => {
    const rows = await api('/api/customers?' + new URLSearchParams({search}));
    $('#ccount').textContent = `${rows.length} customer${rows.length === 1 ? '' : 's'}`;
    $('#clist').innerHTML = rows.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>Customer</th><th>GSTIN</th><th>State</th><th class="right">Invoices</th><th class="right">Billed</th><th class="right">Outstanding</th><th>Last invoice</th></tr></thead><tbody>` +
      rows.map(c => `<tr class="click" data-id="${c.id}"><td><b>${esc(c.name)}</b><div class="sub"><span class="badge ${c.type === 'B2B' ? 'brand' : ''}">${c.type}</span> ${esc(c.phone || '')}</div></td><td class="nowrap num">${esc(c.gstin || '—')}</td><td>${esc(c.state || '—')}</td><td class="right">${c.invoices}</td><td class="right num">${inr(c.billed, 0)}</td><td class="right num">${c.outstanding ? `<b style="color:var(--warn)">${inr(c.outstanding, 0)}</b>` : '—'}</td><td>${fmtDate(c.last_invoice)}</td></tr>`).join('') + '</tbody></table></div>'
      : empty('users', 'No customers yet', 'Add a customer with their GSTIN; the state is filled in for you.');
    $$('#clist tr[data-id]').forEach(tr => tr.onclick = () => openCustomer(Number(tr.dataset.id), ctx, load));
  };
  let t;
  $('#cq').oninput = e => { clearTimeout(t); t = setTimeout(() => { search = e.target.value.trim(); load(); }, 200); };
  $('#addC').onclick = () => customerForm(null, ctx, load);
  await load();
  if (id) openCustomer(id, ctx, load);
}

async function openCustomer(id, ctx, reload) {
  const c = await api(`/api/customers/${id}`);
  const dr = drawer({title: c.name, body: `<div class="grid g-2" style="margin-bottom:16px">
      <div class="card kpi"><div class="label">Billed</div><div class="value num">${inr(c.billed, 0)}</div><div class="foot">${c.invoices} invoice${c.invoices === 1 ? '' : 's'}</div></div>
      <div class="card kpi"><div class="label">Outstanding</div><div class="value num" style="color:${c.outstanding ? 'var(--warn)' : 'inherit'}">${inr(c.outstanding, 0)}</div><div class="foot">last invoice ${fmtDate(c.last_invoice)}</div></div></div>
    <dl class="kv"><dt>Type</dt><dd>${c.type === 'B2B' ? 'Registered business (B2B)' : 'Consumer (B2C)'}</dd><dt>GSTIN</dt><dd class="num">${esc(c.gstin || '—')}</dd><dt>State</dt><dd>${esc(c.state || '—')}${c.state_code ? ` (${esc(c.state_code)})` : ''}</dd>
      <dt>Phone</dt><dd>${esc(c.phone || '—')}</dd><dt>Email</dt><dd>${esc(c.email || '—')}</dd><dt>Address</dt><dd>${esc(c.address || '—')}</dd>${c.notes ? `<dt>Notes</dt><dd>${esc(c.notes)}</dd>` : ''}</dl>
    <h3 style="margin:18px 0 6px">Invoices</h3>${c.invoice_list.length ? `<div class="card"><table class="t"><tbody>${c.invoice_list.map(i => `<tr class="click" data-href="#/invoices/${i.id}"><td><b>${esc(i.number)}</b><div class="sub">${fmtDate(i.date)}</div></td><td class="right"><b class="num">${inr(i.total, 0)}</b><div>${statusBadge(i.status)}</div></td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">No invoices yet.</p>'}`,
    footer: `<button class="btn danger" data-del>${icon('trash')}Delete</button><span style="flex:1"></span><button class="btn" data-edit>Edit</button><a class="btn primary" href="#/invoices/new?customer=${c.id}">${icon('invoice')}New invoice</a>`});
  $$('tr[data-href]', dr).forEach(tr => tr.onclick = () => { location.hash = tr.dataset.href; });
  $('[data-edit]', dr).onclick = () => customerForm(c, ctx, reload);
  $('[data-del]', dr).onclick = async () => {
    if (!await confirmBox({title: 'Delete customer?', text: `“${c.name}” will be deleted. Customers with invoices can't be deleted.`, ok: 'Delete', danger: true})) return;
    try { await api(`/api/customers/${id}`, {method: 'DELETE'}); toast('Customer deleted'); reload(); } catch (e) { toast(e.message, 'bad'); }
  };
}

export async function customerForm(c, ctx, reload, onSaved) {
  const {states} = await api('/api/business');
  const opts = Object.entries(states).map(([k, v]) => `<option value="${k}" ${c?.state_code === k ? 'selected' : ''}>${k} · ${esc(v)}</option>`).join('');
  const dr = drawer({title: c ? 'Edit customer' : 'Add customer', body: `<form id="cform" class="form-grid">
      <label class="field full"><span>Name</span><input class="input" name="name" required minlength="2" value="${esc(c?.name || '')}"></label>
      <label class="field full"><span>GSTIN <span class="muted">(leave empty for consumers)</span></span><input class="input num" name="gstin" maxlength="15" value="${esc(c?.gstin || '')}" placeholder="27ABCDE1234F1Z0" style="text-transform:uppercase"><div class="hint" id="ghint">The state and PAN are read from the GSTIN; the check digit is verified.</div></label>
      <label class="field full"><span>State (place of supply)</span><select class="input" name="state_code"><option value="">Select state</option>${opts}</select></label>
      <label class="field"><span>Phone</span><input class="input" name="phone" value="${esc(c?.phone || '')}"></label>
      <label class="field"><span>Email</span><input class="input" name="email" type="email" value="${esc(c?.email || '')}"></label>
      <label class="field full"><span>Address</span><input class="input" name="address" value="${esc(c?.address || '')}"></label>
      <label class="field full"><span>Notes</span><textarea class="input" name="notes" rows="2">${esc(c?.notes || '')}</textarea></label></form>`,
    footer: `<button class="btn" data-close2>Cancel</button><button class="btn primary" data-save>${c ? 'Save changes' : 'Add customer'}</button>`});
  const f = $('#cform', dr), hint = $('#ghint', dr);
  let t;
  f.gstin.oninput = () => {
    clearTimeout(t);
    const g = f.gstin.value.trim().toUpperCase();
    if (g.length < 15) { hint.className = 'hint'; hint.textContent = g ? `${15 - g.length} more characters` : 'The state and PAN are read from the GSTIN; the check digit is verified.'; f.state_code.disabled = false; return; }
    t = setTimeout(async () => {
      const r = await api('/api/gstin/' + encodeURIComponent(g));
      hint.className = 'hint ' + (r.valid ? 'ok' : 'bad');
      hint.textContent = r.valid ? `✓ Valid GSTIN · ${r.state} · PAN ${r.pan}` : '✗ Not a valid GSTIN (format or check digit)';
      if (r.valid) { f.state_code.value = r.state_code; f.state_code.disabled = true; }
    }, 150);
  };
  if (c?.gstin) f.gstin.dispatchEvent(new Event('input'));
  $('[data-close2]', dr).onclick = closeLayer;
  $('[data-save]', dr).onclick = async () => {
    if (!f.reportValidity()) return;
    const body = {name: f.name.value.trim(), gstin: f.gstin.value.trim().toUpperCase() || null, state_code: f.state_code.value || null,
      phone: f.phone.value.trim() || null, email: f.email.value.trim() || null, address: f.address.value.trim() || null, notes: f.notes.value.trim() || null};
    try {
      const saved = await api(c ? `/api/customers/${c.id}` : '/api/customers', {method: c ? 'PUT' : 'POST', body});
      toast(c ? 'Customer saved' : 'Customer added'); closeLayer(); reload && reload(); onSaved && onSaved(saved);
    } catch (e) { toast(e.message, 'bad'); }
  };
}
