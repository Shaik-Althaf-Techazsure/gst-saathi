import {$, $$, api, esc, icon, inr, rateLabel, rateTag, fmtDate, today, statusBadge, amountInWords, confirmBox, toast, empty, skeleton, waLink} from '../core.js';
import {customerForm} from './customers.js';
import {productForm} from './products.js';

let status = '', search = '';

export async function list(view, {ctx, params}) {
  ctx.title('Invoices', 'Business');
  if (params.get('status') !== null) status = params.get('status') || '';
  view.innerHTML = `<div class="page-head"><div><h1>Invoices</h1><p>GST tax invoices with the rate in force on the invoice date, audited automatically.</p></div>
    <div class="actions"><a class="btn primary" href="#/invoices/new">${icon('plus')}New invoice</a></div></div>
    <div class="card"><div class="toolbar"><input class="input" id="iq" placeholder="Search number or customer" value="${esc(search)}">
      <div class="seg" id="is">${[['', 'All'], ['draft', 'Draft'], ['issued', 'Unpaid'], ['paid', 'Paid'], ['cancelled', 'Cancelled']].map(([k, l]) => `<button data-s="${k}" aria-pressed="${k === status}">${l}</button>`).join('')}</div>
      <span class="muted small" id="icount" style="margin-left:auto"></span></div><div id="ilist">${skeleton(6)}</div></div>`;
  const load = async () => {
    const rows = await api('/api/invoices?' + new URLSearchParams({search, ...(status ? {status} : {})}));
    const sum = rows.filter(r => r.status !== 'cancelled' && r.status !== 'draft').reduce((s, r) => s + r.total, 0);
    $('#icount').textContent = `${rows.length} invoice${rows.length === 1 ? '' : 's'} · ${inr(sum, 0)}`;
    $('#ilist').innerHTML = rows.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>Invoice</th><th>Customer</th><th>Date</th><th>Supply</th><th class="right">Taxable</th><th class="right">GST</th><th class="right">Total</th><th>Status</th></tr></thead><tbody>` +
      rows.map(i => `<tr class="click" data-id="${i.id}"><td><b class="nowrap">${esc(i.number)}</b>${i.flagged ? `<div><span class="badge bad">${icon('alert')}Rate audit</span></div>` : ''}</td><td>${esc(i.customer_name)}<div class="sub num">${esc(i.customer_gstin || 'B2C')}</div></td><td class="nowrap">${fmtDate(i.date)}</td>` +
        `<td><span class="badge">${i.supply === 'inter' ? 'IGST' : 'CGST + SGST'}</span></td><td class="right num">${inr(i.taxable)}</td><td class="right num">${inr(i.cgst + i.sgst + i.igst)}</td><td class="right num"><b>${inr(i.total)}</b></td><td>${statusBadge(i.status)}</td></tr>`).join('') + '</tbody></table></div>'
      : empty('invoice', 'No invoices', 'Create a GST invoice; the rate, HSN and tax split are filled in for you.', '<a class="btn primary" href="#/invoices/new">New invoice</a>');
    $$('#ilist tr[data-id]').forEach(tr => tr.onclick = () => { location.hash = `#/invoices/${tr.dataset.id}`; });
  };
  let t;
  $('#iq').oninput = e => { clearTimeout(t); t = setTimeout(() => { search = e.target.value.trim(); load(); }, 200); };
  $$('#is button').forEach(b => b.onclick = () => { status = b.dataset.s; $$('#is button').forEach(x => x.setAttribute('aria-pressed', x === b)); load(); });
  await load();
}

export async function editor(view, {id, ctx, params}) {
  const existing = id ? await api(`/api/invoices/${id}`) : null;
  if (existing && existing.status !== 'draft') { location.hash = `#/invoices/${id}`; return; }
  ctx.title(existing ? `Edit ${existing.number}` : 'New invoice', 'Invoices');
  let [customers, products, biz] = await Promise.all([api('/api/customers'), api('/api/products'), api('/api/business')]);
  const pmap = () => Object.fromEntries(products.map(p => [p.id, p]));
  let lines = existing ? existing.items.map(it => ({product_id: it.product_id, description: it.description, qty: it.qty, price: it.price, rate: null, override: false}))
    : [{product_id: params.get('product') ? Number(params.get('product')) : null, description: '', qty: 1, price: 0, rate: null, override: false}];
  if (!existing && params.get('product')) { const p = pmap()[Number(params.get('product'))]; if (p) lines[0].price = p.price; }
  const custOpts = sel => `<option value="">Select customer…</option>` + customers.map(c => `<option value="${c.id}" ${String(c.id) === String(sel) ? 'selected' : ''}>${esc(c.name)}${c.gstin ? ' · ' + c.gstin : ''}</option>`).join('') + '<option value="__new">+ Add new customer</option>';
  const prodOpts = sel => '<option value="">Custom item…</option>' + products.map(p => `<option value="${p.id}" ${String(p.id) === String(sel) ? 'selected' : ''}>${esc(p.name)} · ${rateLabel(p.current_rate)}</option>`).join('') + '<option value="__new">+ Add new product</option>';

  view.innerHTML = `<div class="page-head"><div><h1>${existing ? `Edit ${esc(existing.number)}` : 'New GST invoice'}</h1><p>Rates are taken from each product's official entry as in force on the invoice date. Supply type follows the customer's state.</p></div></div>
  <div class="grid g-21">
    <div class="stack">
      <div class="card card-b"><div class="form-grid">
        <label class="field"><span>Customer</span><select class="input" id="cust">${custOpts(existing?.customer_id || params.get('customer') || '')}</select><div class="hint" id="custHint"></div></label>
        <label class="field"><span>Invoice date</span><input class="input" type="date" id="idate" value="${existing?.date || today()}"></label></div></div>
      <div class="card"><div class="card-h"><h2>Items</h2><div class="actions"><button class="btn sm" id="addLine">${icon('plus')}Add line</button></div></div>
        <div class="table-wrap"><table class="t lines"><thead><tr><th style="min-width:220px">Item</th><th style="width:90px">Qty</th><th style="width:120px">Price ₹</th><th style="width:110px">GST</th><th class="right" style="width:120px">Amount</th><th></th></tr></thead><tbody id="lineRows"></tbody></table></div></div>
      <div class="card card-b"><label class="field"><span>Notes (printed on the invoice)</span><textarea class="input" id="inotes" rows="2">${esc(existing?.notes || '')}</textarea></label></div>
    </div>
    <div class="stack"><div class="card"><div class="card-h"><h2>Summary</h2><span class="badge" id="supplyBadge">—</span></div><div class="card-b"><div class="totals" id="totals"><div class="muted">Add items to see totals.</div></div></div>
      <div class="drawer-f" style="border-radius:0 0 12px 12px"><button class="btn" id="saveDraft">Save draft</button><button class="btn primary" id="issue">${icon('check')}Issue invoice</button></div></div>
      <div class="card card-b small muted">${icon('shield')} Each line's rate is checked against the rate table on the invoice date. If you override a rate, the invoice audit on the dashboard will flag it.</div></div>
  </div>`;

  const custSel = $('#cust'), dateIn = $('#idate');
  const renderLines = () => {
    $('#lineRows').innerHTML = lines.map((l, i) => `<tr data-i="${i}"><td><select class="input" data-f="product_id">${prodOpts(l.product_id)}</select>
        ${l.product_id ? '' : `<input class="input" data-f="description" placeholder="Description" value="${esc(l.description)}" style="margin-top:6px">`}<div class="sub" data-info></div></td>
      <td><input class="input num" data-f="qty" type="number" min="0.001" step="any" value="${l.qty}"></td>
      <td><input class="input num" data-f="price" type="number" min="0" step="0.01" value="${l.price}"></td>
      <td><select class="input" data-f="rate">${['auto', 0, 0.25, 1.5, 3, 5, 18, 40].map(r => `<option value="${r}" ${(r === 'auto' && !l.override) || (l.override && Number(l.rate) === r) ? 'selected' : ''}>${r === 'auto' ? 'Auto' : rateLabel(r)}</option>`).join('')}</select></td>
      <td class="right num" data-amt>—</td><td><button class="icon-btn" data-rm title="Remove line" ${lines.length === 1 ? 'disabled' : ''}>${icon('trash')}</button></td></tr>`).join('');
    $$('#lineRows tr').forEach(tr => {
      const i = Number(tr.dataset.i);
      $$('[data-f]', tr).forEach(inp => inp.onchange = inp.oninput = async e => {
        const f = inp.dataset.f;
        if (f === 'product_id') {
          if (inp.value === '__new') { productForm(null, ctx, null, async saved => { products = await api('/api/products'); lines[i].product_id = saved.id; lines[i].price = saved.price; renderLines(); preview(); }); inp.value = lines[i].product_id || ''; return; }
          if (e.type === 'input') return;
          lines[i].product_id = inp.value ? Number(inp.value) : null;
          const p = pmap()[lines[i].product_id];
          if (p) lines[i].price = p.price;
          lines[i].override = false; renderLines();
        } else if (f === 'rate') { lines[i].override = inp.value !== 'auto'; lines[i].rate = lines[i].override ? Number(inp.value) : null; }
        else if (f === 'description') lines[i].description = inp.value;
        else lines[i][f] = Number(inp.value);
        schedule();
      });
      $('[data-rm]', tr).onclick = () => { lines.splice(i, 1); renderLines(); schedule(); };
    });
    schedule();
  };
  let pt;
  const schedule = () => { clearTimeout(pt); pt = setTimeout(preview, 250); };
  const body = st => ({customer_id: Number(custSel.value), date: dateIn.value, status: st, notes: $('#inotes').value.trim() || null,
    items: lines.filter(l => l.product_id || l.description).map(l => ({product_id: l.product_id, description: l.product_id ? null : l.description, qty: l.qty || 0, price: l.price || 0, rate: l.override ? l.rate : null}))});
  async function preview() {
    const c = customers.find(x => String(x.id) === custSel.value);
    $('#custHint').innerHTML = c ? `${esc(c.state || 'State not set')}${c.gstin ? ' · ' + esc(c.gstin) : ' · consumer (B2C)'}` : '';
    const b = body('draft');
    if (!c || !b.items.length || b.items.some(it => !(it.qty > 0))) { $('#totals').innerHTML = '<div class="muted">Pick a customer and add items to see totals.</div>'; $('#supplyBadge').textContent = '—'; return; }
    try {
      const d = await api('/api/invoices/preview', {method: 'POST', body: b});
      $('#supplyBadge').textContent = d.supply === 'inter' ? `Inter-state · IGST (${c.state})` : `Intra-state · CGST + SGST (${biz.state})`;
      let k = 0;
      $$('#lineRows tr').forEach(tr => {
        const l = lines[Number(tr.dataset.i)];
        if (!(l.product_id || l.description)) return;
        const dl = d.lines[k++]; if (!dl) return;
        $('[data-amt]', tr).innerHTML = `${inr(dl.taxable)}<div class="sub">+ ${inr(dl.cgst + dl.sgst + dl.igst)} GST</div>`;
        const p = pmap()[l.product_id];
        const auto = !l.override;
        $('[data-info]', tr).innerHTML = `HSN ${esc(dl.hsn || '—')} · ${rateTag(dl.rate)} ${auto ? (p?.official ? `in force on ${fmtDate(dateIn.value)} · ${esc(p.official.source)}` : '') : '<span class="badge warn">manual rate</span>'}` +
          (p && p.compliance === 'rate_changed' && auto ? ` <span class="badge ok">${icon('check')}using new rate</span>` : '');
      });
      $('#totals').innerHTML = `<div><span>Taxable value</span><b class="num">${inr(d.taxable)}</b></div>` +
        (d.supply === 'inter' ? `<div><span>IGST</span><b class="num">${inr(d.igst)}</b></div>` : `<div><span>CGST</span><b class="num">${inr(d.cgst)}</b></div><div><span>SGST</span><b class="num">${inr(d.sgst)}</b></div>`) +
        `<div class="grand"><span>Total</span><span class="num">${inr(d.total)}</span></div><div class="small muted" style="display:block">${esc(amountInWords(d.total))}</div>`;
    } catch (e) { $('#totals').innerHTML = `<div style="color:var(--bad)">${esc(e.message)}</div>`; }
  }
  custSel.onchange = () => {
    if (custSel.value === '__new') { custSel.value = ''; customerForm(null, ctx, null, async saved => { customers = await api('/api/customers'); custSel.innerHTML = custOpts(saved.id); preview(); }); return; }
    preview();
  };
  dateIn.onchange = preview;
  $('#addLine').onclick = () => { lines.push({product_id: null, description: '', qty: 1, price: 0, rate: null, override: false}); renderLines(); };
  const save = async st => {
    if (!custSel.value) { toast('Choose a customer first', 'bad'); return; }
    try {
      const inv = await api(existing ? `/api/invoices/${existing.id}` : '/api/invoices', {method: existing ? 'PUT' : 'POST', body: body(st)});
      toast(st === 'draft' ? `Draft ${inv.number} saved` : `Invoice ${inv.number} issued`);
      ctx.refresh(); location.hash = `#/invoices/${inv.id}`;
    } catch (e) { toast(e.message, 'bad'); }
  };
  $('#saveDraft').onclick = () => save('draft');
  $('#issue').onclick = () => save('issued');
  renderLines();
}

export async function view(root, {id, ctx}) {
  root.innerHTML = skeleton(8);
  const inv = await api(`/api/invoices/${id}`);
  ctx.title(inv.number, 'Invoices');
  const b = inv.business, c = inv.customer || {};
  const inter = inv.supply === 'inter';
  const share = `Invoice ${inv.number} from ${b.name}\nDate: ${fmtDate(inv.date)}\nAmount: ${inr(inv.total)} (incl. GST ${inr(inv.cgst + inv.sgst + inv.igst)})`;
  root.innerHTML = `<div class="page-head no-print"><div><h1>${esc(inv.number)} ${statusBadge(inv.status)}</h1><p>${esc(c.name || '')} · ${fmtDate(inv.date)} · ${inter ? 'Inter-state (IGST)' : 'Intra-state (CGST + SGST)'}</p></div>
    <div class="actions">
      ${inv.status === 'draft' ? `<a class="btn" href="#/invoices/${inv.id}/edit">Edit</a><button class="btn danger" data-act="delete">${icon('trash')}Delete</button><button class="btn primary" data-act="issued">${icon('check')}Issue</button>` : ''}
      ${inv.status === 'issued' ? `<button class="btn" data-act="cancelled">Cancel invoice</button><button class="btn primary" data-act="paid">${icon('check')}Mark as paid</button>` : ''}
      <a class="btn" target="_blank" rel="noopener" href="${waLink(share)}">${icon('share')}WhatsApp</a>
      <button class="btn" data-print>${icon('print')}Print / PDF</button></div></div>
  ${inv.flags.map(f => `<div class="banner bad no-print">${icon('alert')}<span><b>Rate audit:</b> ${esc(f.description)} was charged ${rateLabel(f.charged)}, but the rate on ${fmtDate(f.date)} was <b>${rateLabel(f.should_be)}</b> (${esc(f.rule)}, from ${esc(f.effective)}). GST difference: <b>${inr(Math.abs(f.tax_difference))}</b>. Issue a credit note to the customer.</span></div>`).join('')}
  <article class="doc">
    <div class="doc-head"><div><div style="font-size:18px;font-weight:750">${esc(b.name)}</div><div class="small">${esc(b.address || '')}</div><div class="small">GSTIN: <b>${esc(b.gstin || 'Unregistered')}</b> · State: ${esc(b.state)} (${esc(b.state_code)})</div></div>
      <div class="right"><div class="t">TAX INVOICE</div><div class="small">Invoice no. <b>${esc(inv.number)}</b></div><div class="small">Date: <b>${fmtDate(inv.date)}</b></div><div class="small">Place of supply: <b>${esc(c.state || b.state)} (${esc(c.state_code || b.state_code)})</b></div></div></div>
    <div class="parties"><div class="box"><div class="lbl">Bill to</div><b>${esc(c.name || '')}</b><div>${esc(c.address || '')}</div><div>GSTIN: ${esc(c.gstin || 'Unregistered (B2C)')}</div></div>
      <div class="box"><div class="lbl">Supply</div>${inter ? 'Inter-state supply: IGST applies' : 'Intra-state supply: CGST + SGST apply'}<div class="small muted" style="margin-top:4px">Rates as in force on ${fmtDate(inv.date)} under the CBIC goods rate notifications.</div></div></div>
    <table><thead><tr><th>#</th><th>Description</th><th>HSN</th><th class="right">Qty</th><th class="right">Rate ₹</th><th class="right">Taxable ₹</th><th class="right">GST</th>${inter ? '<th class="right">IGST ₹</th>' : '<th class="right">CGST ₹</th><th class="right">SGST ₹</th>'}<th class="right">Total ₹</th></tr></thead>
      <tbody>${inv.items.map((it, i) => `<tr><td>${i + 1}</td><td>${esc(it.description)}</td><td class="nowrap">${esc(it.hsn || '')}</td><td class="right">${it.qty} ${esc(it.unit || '')}</td><td class="right">${inr(it.price).slice(1)}</td><td class="right">${inr(it.taxable).slice(1)}</td><td class="right">${rateLabel(it.rate)}</td>${inter ? `<td class="right">${inr(it.igst).slice(1)}</td>` : `<td class="right">${inr(it.cgst).slice(1)}</td><td class="right">${inr(it.sgst).slice(1)}</td>`}<td class="right">${inr(it.total).slice(1)}</td></tr>`).join('')}</tbody></table>
    <div class="sum"><div><div class="words"><b>Amount in words:</b> ${esc(amountInWords(inv.total))}</div>
      <table style="margin-top:12px"><thead><tr><th>HSN</th><th class="right">GST</th><th class="right">Taxable ₹</th>${inter ? '<th class="right">IGST ₹</th>' : '<th class="right">CGST ₹</th><th class="right">SGST ₹</th>'}</tr></thead><tbody>${inv.hsn_summary.map(h => `<tr><td>${esc(h.hsn)}</td><td class="right">${rateLabel(h.rate)}</td><td class="right">${inr(h.taxable).slice(1)}</td>${inter ? `<td class="right">${inr(h.igst).slice(1)}</td>` : `<td class="right">${inr(h.cgst).slice(1)}</td><td class="right">${inr(h.sgst).slice(1)}</td>`}</tr>`).join('')}</tbody></table>
      ${inv.notes ? `<p class="small"><b>Notes:</b> ${esc(inv.notes)}</p>` : ''}</div>
      <div class="totals"><div><span>Taxable value</span><b>${inr(inv.taxable)}</b></div>${inter ? `<div><span>IGST</span><b>${inr(inv.igst)}</b></div>` : `<div><span>CGST</span><b>${inr(inv.cgst)}</b></div><div><span>SGST</span><b>${inr(inv.sgst)}</b></div>`}<div class="grand"><span>Total</span><span>${inr(inv.total)}</span></div></div></div>
    <div class="foot"><div>GST rates checked by GST Saathi against the official CBIC rate notifications.<br>This is a computer-generated invoice.</div><div class="right">For ${esc(b.name)}<br><br><br>Authorised signatory</div></div>
  </article>`;
  $('[data-print]', root).onclick = () => window.print();
  $$('[data-act]', root).forEach(btn => btn.onclick = async () => {
    const act = btn.dataset.act;
    if (act === 'delete') {
      if (!await confirmBox({title: 'Delete draft?', text: `${inv.number} will be deleted permanently.`, ok: 'Delete', danger: true})) return;
      await api(`/api/invoices/${id}`, {method: 'DELETE'}); toast('Draft deleted'); location.hash = '#/invoices'; return;
    }
    if (act === 'cancelled' && !await confirmBox({title: 'Cancel invoice?', text: `${inv.number} will be marked cancelled and left out of sales and GST totals.`, ok: 'Cancel invoice', danger: true})) return;
    await api(`/api/invoices/${id}`, {method: 'PATCH', body: {status: act}});
    toast({issued: 'Invoice issued', paid: 'Marked as paid', cancelled: 'Invoice cancelled'}[act]);
    ctx.refresh(); view(root, {id, ctx});
  });
}
