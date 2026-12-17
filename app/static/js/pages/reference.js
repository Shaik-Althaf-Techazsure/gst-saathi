import {$, $$, api, esc, icon, inr, rateLabel, rateTag, entryCard, drawer, skeleton, empty} from '../core.js';
import {productForm} from './products.js';

const RATES = [null, 0, 0.25, 1.5, 3, 5, 18, 40];
let bRate = null, bChanged = false, bOffset = 0;

export async function rates(view, {ctx, params}) {
  ctx.title('Rate explorer', 'GST reference');
  const q0 = params.get('q') || '';
  view.innerHTML = `<div class="page-head"><div><h1>Official rate table</h1><p>All ${ctx.meta ? ctx.meta.entries.toLocaleString('en-IN') : ''} goods entries of Notifications 9/2025 and 10/2025-Central Tax (Rate), with every 2026 amendment applied. In force on ${esc(ctx.meta?.as_of || '')}.</p></div></div>
    <div class="card"><div class="toolbar"><input class="input" id="rq" placeholder="Search description or HSN" value="${esc(q0)}">
      <div class="seg" id="rseg">${RATES.map(r => `<button data-r="${r}" aria-pressed="${r === bRate}">${r === null ? 'All' : rateLabel(r)}</button>`).join('')}</div>
      <label class="check"><input type="checkbox" id="rch" ${bChanged ? 'checked' : ''}> Changed in 2026</label><span class="muted small" id="rcount" style="margin-left:auto"></span></div>
      <div id="rlist">${skeleton(8)}</div><div class="toolbar" style="justify-content:flex-end;border-top:1px solid var(--line-2);border-bottom:0"><button class="btn sm" id="rprev">Previous</button><button class="btn sm" id="rnext">Next</button></div></div>`;
  const LIM = 25;
  const load = async () => {
    const p = new URLSearchParams({q: $('#rq').value.trim(), limit: LIM, offset: bOffset});
    if (bRate !== null) p.set('rate', bRate);
    if (bChanged) p.set('changed', 'true');
    const d = await api('/api/rates?' + p);
    $('#rcount').textContent = d.total ? `${d.offset + 1}–${Math.min(d.offset + d.limit, d.total)} of ${d.total}` : '';
    $('#rlist').innerHTML = d.items.length ? `<div class="table-wrap"><table class="t"><thead><tr><th class="right">GST</th><th>HSN</th><th>Description</th><th>Source</th><th></th></tr></thead><tbody>` +
      d.items.map(e => `<tr><td class="right">${rateTag(e.gst_rate)}</td><td class="nowrap">${esc(e.hsn || '—')}</td><td style="max-width:520px">${esc(e.description)}${e.change_note ? `<div class="sub" style="color:var(--warn)">${esc(e.change_note)}</div>` : ''}</td>` +
        `<td class="small">${esc(e.schedule_label)}, S. No. ${esc(e.sno)}<div class="sub">${esc(e.source)} · from ${esc(e.effective_label)}</div></td><td><button class="btn sm" data-add="${esc(e.entry_id)}">${icon('plus')}Catalog</button></td></tr>`).join('') + '</tbody></table></div>'
      : empty('book', 'No entries match', 'Try another word or the HSN code.');
    $('#rprev').disabled = d.offset === 0; $('#rnext').disabled = d.offset + d.limit >= d.total;
    $$('[data-add]', view).forEach(b => b.onclick = async () => productForm({name: '', entry: await api('/api/rates/' + b.dataset.add)}, ctx, null));
  };
  let t;
  $('#rq').oninput = () => { clearTimeout(t); t = setTimeout(() => { bOffset = 0; load(); }, 220); };
  $$('#rseg button').forEach(b => b.onclick = () => { bRate = b.dataset.r === 'null' ? null : Number(b.dataset.r); $$('#rseg button').forEach(x => x.setAttribute('aria-pressed', x === b)); bOffset = 0; load(); });
  $('#rch').onchange = e => { bChanged = e.target.checked; bOffset = 0; load(); };
  $('#rprev').onclick = () => { bOffset = Math.max(0, bOffset - LIM); load(); };
  $('#rnext').onclick = () => { bOffset += LIM; load(); };
  await load();
}

export async function changes(view, {ctx}) {
  ctx.title('What changed', 'GST reference');
  view.innerHTML = skeleton(6);
  const [groups, products] = await Promise.all([api('/api/changes'), api('/api/products')]);
  const mine = new Set(products.map(p => p.entry_id).filter(Boolean));
  view.innerHTML = `<div class="page-head"><div><h1>What changed in GST</h1><p>Every rate change since GST 2.0, by notification and the date it took effect. Items in your catalog are highlighted.</p></div></div>
    <div class="card card-b"><ul class="timeline">${groups.map(g => {
      const hit = g.items.filter(e => mine.has(e.entry_id));
      return `<li class="${hit.length ? 'mine' : ''}"><div class="when">${esc(g.effective_label)} ${hit.length ? `<span class="badge warn">${icon('alert')}affects your catalog</span>` : ''}</div><div class="notif">Notification ${esc(g.notification)}</div>` +
        (g.overhaul ? `<p style="margin:0">GST 2.0: the old four-slab structure was replaced by 5% and 18%, with 40% for sin goods and special rates for precious metals. Entries in force from this date:</p><div class="row" style="margin-top:8px">${Object.entries(g.counts).map(([k, v]) => `<span class="badge">${esc(k)} · ${v}</span>`).join('')}</div>`
          : g.items.map(e => `<div class="item">${rateTag(e.gst_rate)} <b>${esc(e.description.slice(0, 110))}${e.description.length > 110 ? '…' : ''}</b> <span class="muted">HSN ${esc(e.hsn || '—')}</span>${mine.has(e.entry_id) ? ' <span class="badge warn">in your catalog</span>' : ''}<div class="small muted">${esc(e.change_note)}</div></div>`).join('')) + '</li>';
    }).join('')}</ul></div>`;
}

export async function calculator(view, {ctx, params}) {
  ctx.title('GST calculator', 'GST reference');
  const r0 = params.get('rate') ?? '18';
  view.innerHTML = `<div class="page-head"><div><h1>GST calculator</h1><p>Split any amount into taxable value, CGST + SGST or IGST, before or including GST.</p></div></div>
  <div class="grid g-12"><div class="card card-b"><form id="cf" class="stack">
      <label class="field"><span>Amount (₹)</span><input class="input num" id="camt" type="number" min="0.01" step="0.01" value="1000" required></label>
      <label class="field"><span>GST rate</span><select class="input" id="crate">${[0, 0.25, 1.5, 3, 5, 18, 40].map(r => `<option value="${r}" ${String(r) === String(Number(r0)) ? 'selected' : ''}>${rateLabel(r)}</option>`).join('')}</select></label>
      <div class="field"><span style="display:block;font-size:12.5px;font-weight:600;color:var(--ink-2);margin-bottom:5px">Amount is</span><div class="seg" id="cinc"><button type="button" data-v="0" aria-pressed="true">Before GST</button><button type="button" data-v="1" aria-pressed="false">Including GST</button></div></div>
      <div class="field"><span style="display:block;font-size:12.5px;font-weight:600;color:var(--ink-2);margin-bottom:5px">Supply</span><div class="seg" id="csup"><button type="button" data-v="intra" aria-pressed="true">Within state</button><button type="button" data-v="inter" aria-pressed="false">Other state</button></div></div>
    </form></div><div class="card"><div class="card-h"><h2>Result</h2></div><div class="card-b" id="cout"></div></div></div>`;
  const val = id => $$(`#${id} button`).find(b => b.getAttribute('aria-pressed') === 'true').dataset.v;
  const run = async () => {
    const amount = Number($('#camt').value);
    if (!(amount > 0)) { $('#cout').innerHTML = '<p class="muted">Enter an amount.</p>'; return; }
    const d = await api('/api/calc', {method: 'POST', body: {amount, rate: Number($('#crate').value), inclusive: val('cinc') === '1', supply: val('csup')}});
    const rows = [['Taxable value', d.taxable_value], ...(d.supply === 'inter' ? [[`IGST ${rateLabel(d.gst_rate)}`, d.igst]] : [[`CGST ${rateLabel(d.gst_rate / 2)}`, d.cgst], [`SGST ${rateLabel(d.gst_rate / 2)}`, d.sgst]]), ['Total GST', d.total_tax]];
    $('#cout').innerHTML = `<div class="totals">${rows.map(([k, v]) => `<div><span>${esc(k)}</span><b class="num">${inr(v)}</b></div>`).join('')}<div class="grand"><span>Invoice total</span><span class="num">${inr(d.invoice_total)}</span></div></div>`;
  };
  $$('#cinc button, #csup button').forEach(b => b.onclick = () => { $$('button', b.parentElement).forEach(x => x.setAttribute('aria-pressed', x === b)); run(); });
  $('#camt').oninput = run; $('#crate').onchange = run;
  run();
}
