import {$, $$, api, esc, icon, inr, rateTag, rateLabel, complianceBadge, entryCard, entryPicker, drawer, closeLayer, confirmBox, toast, empty, skeleton} from '../core.js';

let filter = 'all', search = '';

export async function render(view, {id, ctx, params}) {
  ctx.title('Products', 'Business');
  view.innerHTML = `<div class="page-head"><div><h1>Product catalog</h1><p>Every product is linked to its entry in the official rate notifications, so its GST rate stays correct when the law changes.</p></div>
    <div class="actions"><a class="btn" href="#/products/import">${icon('upload')}Import items</a><button class="btn primary" id="addP">${icon('plus')}Add product</button></div></div>
    <div class="card"><div class="toolbar"><input class="input" id="pq" placeholder="Search name, SKU or HSN" value="${esc(search)}">
      <div class="seg" id="pf">${[['all', 'All'], ['rate_changed', 'Rate changed'], ['unmapped', 'Not mapped'], ['ok', 'In sync']].map(([k, l]) => `<button data-f="${k}" aria-pressed="${k === filter}">${l}</button>`).join('')}</div>
      <span class="muted small" id="pcount" style="margin-left:auto"></span></div><div id="plist">${skeleton(5)}</div></div>`;
  const load = async () => {
    const rows = await api('/api/products?' + new URLSearchParams({search, ...(filter !== 'all' ? {compliance: filter} : {})}));
    $('#pcount').textContent = `${rows.length} product${rows.length === 1 ? '' : 's'}`;
    $('#plist').innerHTML = rows.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>Product</th><th>HSN</th><th>Official entry</th><th class="right">GST</th><th class="right">Price</th><th>Status</th></tr></thead><tbody>` +
      rows.map(p => `<tr class="click" data-id="${p.id}"><td><b>${esc(p.name)}</b><div class="sub">${esc(p.sku || '')} · per ${esc(p.unit)}</div></td><td class="nowrap">${esc(p.hsn || '—')}</td>` +
        `<td style="max-width:360px">${p.official ? `<span class="clamp">${esc(p.official.description)}</span><div class="sub">${esc(p.official.schedule_label)}, S. No. ${esc(p.official.sno)} · ${esc(p.official.source)}</div>` : '<span class="muted">Not linked</span>'}</td>` +
        `<td class="right nowrap">${p.compliance === 'rate_changed' ? `<s class="muted">${rateLabel(p.saved_rate)}</s> ` : ''}${rateTag(p.current_rate)}</td><td class="right num">${inr(p.price)}</td><td>${complianceBadge(p)}</td></tr>`).join('') + '</tbody></table></div>'
      : empty('box', 'No products here', filter === 'all' ? 'Add your first product and link it to its official GST entry.' : 'Nothing matches this filter.');
    $$('#plist tr[data-id]').forEach(tr => tr.onclick = () => openProduct(Number(tr.dataset.id), ctx, load));
  };
  let t;
  $('#pq').oninput = e => { clearTimeout(t); t = setTimeout(() => { search = e.target.value.trim(); load(); }, 200); };
  $$('#pf button').forEach(b => b.onclick = () => { filter = b.dataset.f; $$('#pf button').forEach(x => x.setAttribute('aria-pressed', x === b)); load(); });
  $('#addP').onclick = () => productForm(null, ctx, load);
  await load();
  if (id) openProduct(id, ctx, load);
  if (params.get('entry')) {
    const e = await api('/api/rates/' + params.get('entry'));
    productForm({name: params.get('name') || '', entry: e}, ctx, load);
  }
}

async function openProduct(id, ctx, reload) {
  const p = await api(`/api/products/${id}`);
  const fix = p.compliance === 'rate_changed'
    ? `<div class="banner bad" style="margin:0 0 14px">${icon('alert')}<span>Saved at ${rateLabel(p.saved_rate)} on ${esc(p.rate_saved_on)}; the law now says <b>${rateLabel(p.current_rate)}</b>. ${esc(p.official.change_note || '')}</span><div class="actions"><button class="btn sm primary" data-sync>Update to ${rateLabel(p.current_rate)}</button></div></div>` : '';
  const dr = drawer({title: p.name, body: `${fix}
    <dl class="kv"><dt>SKU</dt><dd>${esc(p.sku || '—')}</dd><dt>Price</dt><dd>${inr(p.price)} per ${esc(p.unit)}</dd><dt>GST rate</dt><dd>${rateTag(p.current_rate)} ${complianceBadge(p)}</dd>
    <dt>Sold</dt><dd>${Number(p.sold.qty).toLocaleString('en-IN')} ${esc(p.unit)} · ${inr(p.sold.taxable, 0)} taxable</dd>${p.notes ? `<dt>Notes</dt><dd>${esc(p.notes)}</dd>` : ''}</dl>
    <h3 style="margin:18px 0 6px">Official GST entry</h3>${p.official ? entryCard(p.official) : '<p class="muted">Not linked yet. Edit the product to link it.</p>'}`,
    footer: `<button class="btn danger" data-del>${icon('trash')}Delete</button><span style="flex:1"></span><a class="btn" href="#/invoices/new?product=${p.id}">${icon('invoice')}Invoice it</a><button class="btn primary" data-edit>Edit</button>`});
  $('[data-edit]', dr).onclick = () => productForm({...p, entry: p.official}, ctx, reload);
  const sync = $('[data-sync]', dr);
  if (sync) sync.onclick = async () => { await api(`/api/products/${id}/sync`, {method: 'POST'}); toast('Rate updated'); ctx.refresh(); reload(); openProduct(id, ctx, reload); };
  $('[data-del]', dr).onclick = async () => {
    if (!await confirmBox({title: 'Delete product?', text: `“${p.name}” will be removed from your catalog. Past invoices keep their lines.`, ok: 'Delete', danger: true})) return;
    await api(`/api/products/${id}`, {method: 'DELETE'}); toast('Product deleted'); ctx.refresh(); reload();
  };
}

export function productForm(p, ctx, reload, onSaved) {
  let entry = p?.entry || null;
  const dr = drawer({title: p?.id ? 'Edit product' : 'Add product', body: `<form id="pform" class="form-grid">
      <label class="field full"><span>Product name</span><input class="input" name="name" required minlength="2" value="${esc(p?.name || '')}" placeholder="e.g. Pure cow ghee 1 L"></label>
      <label class="field"><span>SKU</span><input class="input" name="sku" value="${esc(p?.sku || '')}"></label>
      <label class="field"><span>Unit</span><input class="input" name="unit" value="${esc(p?.unit || 'pcs')}"></label>
      <label class="field"><span>Price (₹, before GST)</span><input class="input" name="price" type="number" min="0" step="0.01" value="${p?.price ?? ''}"></label>
      <div class="field full"><span style="display:block;font-size:12.5px;font-weight:600;color:var(--ink-2);margin-bottom:5px">Official GST entry</span><div id="picker"></div>
        <div class="hint">Search by product name or HSN. The rate, HSN and notification come from the official table, never from a guess.</div></div>
      <label class="field full"><span>Notes</span><textarea class="input" name="notes" rows="2">${esc(p?.notes || '')}</textarea></label></form>`,
    footer: `<button class="btn" data-close2>Cancel</button><button class="btn primary" data-save>${p?.id ? 'Save changes' : 'Add product'}</button>`});
  entryPicker($('#picker', dr), {initial: entry ? '' : (p?.name || ''), selected: entry, onPick: e => { entry = e; }});
  const nameIn = $('[name=name]', dr), pq = $('#picker [data-q]', dr);
  nameIn.addEventListener('change', () => { if (!entry && !pq.value) { pq.value = nameIn.value; pq.dispatchEvent(new Event('input')); } });
  $('[data-close2]', dr).onclick = closeLayer;
  $('[data-save]', dr).onclick = async () => {
    const f = $('#pform', dr);
    if (!f.reportValidity()) return;
    const body = {name: f.name.value.trim(), sku: f.sku.value.trim() || null, unit: f.unit.value.trim() || 'pcs',
      price: Number(f.price.value || 0), entry_id: entry?.entry_id || null, notes: f.notes.value.trim() || null};
    try {
      const saved = await api(p?.id ? `/api/products/${p.id}` : '/api/products', {method: p?.id ? 'PUT' : 'POST', body});
      toast(p?.id ? 'Product saved' : `Added ${saved.name} at ${rateLabel(saved.current_rate)}`);
      closeLayer(); ctx?.refresh(); reload && reload(); onSaved && onSaved(saved);
    } catch (e) { toast(e.message, 'bad'); }
  };
}
