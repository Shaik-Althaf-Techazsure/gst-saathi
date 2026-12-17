import {$, api, esc, icon, inr, rateLabel, fmtDate, skeleton, empty} from '../core.js';

// GSTR-1 for a month, from issued and paid invoices (app/gstr1.py).
const SECTIONS = [['b2b', '4A · B2B', 'Sales to registered buyers'], ['b2cl', '5 · B2C large', 'Inter-state, unregistered, invoice above ₹1 lakh'],
  ['b2cs', '7 · B2C small', 'Other sales to unregistered buyers']];

export async function render(view, {ctx, params}) {
  ctx.title('GST returns', 'Business');
  view.innerHTML = skeleton(5);
  const periods = await api('/api/gstr1/periods');
  if (!periods.length) {
    view.innerHTML = empty('invoice', 'No invoices yet', 'GSTR-1 is built from your issued invoices. Create one to see it here.',
      '<a class="btn primary" href="#/invoices/new">New invoice</a>');
    return;
  }
  const period = params.get('period') && periods.includes(params.get('period')) ? params.get('period') : periods[0];
  const r = await api('/api/gstr1?period=' + period);
  const s = r.summary, j = r.json;
  const STATE = code => code ? `${code} ${r.states[code] || ''}` : '';
  const dl = fmt => `/api/gstr1/download?period=${period}&fmt=${fmt}`;
  const mlabel = p => new Date(p + '-01T00:00:00').toLocaleDateString('en-IN', {month: 'long', year: 'numeric'});
  const warn = r.warnings;
  const rateWarn = warn.filter(w => w.kind === 'rate'), otherWarn = warn.filter(w => w.kind !== 'rate');
  const tax = x => inr(x.igst + x.cgst + x.sgst);
  const idt = d => fmtDate(d.split('-').reverse().join('-'));
  const tbl = (head, rows, emptyText) => rows.length
    ? `<div class="table-wrap"><table class="t"><thead><tr>${head.map(h => `<th class="${/₹|Qty|Rate|Value|Tax|IGST|CGST|SGST|Total|Cancelled|Net/.test(h) ? 'right' : ''}">${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`
    : `<p class="muted" style="padding:14px 16px;margin:0">${emptyText}</p>`;
  const num = v => `<td class="right num">${v}</td>`;

  const b2bRows = j.b2b.flatMap(g => g.inv.map(inv => {
    const t = inv.itms.reduce((a, it) => ({tx: a.tx + it.itm_det.txval, tax: a.tax + it.itm_det.iamt + it.itm_det.camt + it.itm_det.samt}), {tx: 0, tax: 0});
    return `<tr><td><b>${esc(r.names[g.ctin] || '')}</b><div class="sub">${esc(g.ctin)}</div></td><td>${esc(inv.inum)}<div class="sub">${idt(inv.idt)}</div></td><td>${esc(STATE(inv.pos))}</td>${num(inv.itms.map(i => rateLabel(i.itm_det.rt)).join(', '))}${num(inr(t.tx))}${num(inr(t.tax))}${num(inr(inv.val))}</tr>`;
  }));
  const b2clRows = j.b2cl.flatMap(p => p.inv.map(inv => {
    const t = inv.itms.reduce((a, it) => ({tx: a.tx + it.itm_det.txval, tax: a.tax + it.itm_det.iamt}), {tx: 0, tax: 0});
    return `<tr><td>${esc(inv.inum)}<div class="sub">${idt(inv.idt)}</div></td><td>${esc(STATE(p.pos))}</td>${num(inv.itms.map(i => rateLabel(i.itm_det.rt)).join(', '))}${num(inr(t.tx))}${num(inr(t.tax))}${num(inr(inv.val))}</tr>`;
  }));
  const b2csRows = j.b2cs.map(x => `<tr><td>${x.sply_ty === 'INTER' ? 'Inter-state' : 'Within state'}</td><td>${esc(STATE(x.pos))}</td>${num(rateLabel(x.rt))}${num(inr(x.txval))}${num(inr(x.iamt))}${num(inr(x.camt))}${num(inr(x.samt))}</tr>`);
  const hsnRows = rows => rows.map(x => `<tr><td><b>${esc(x.hsn_sc)}</b><div class="sub">${esc(x.desc)}</div></td><td>${esc(x.uqc)}</td>${num(Number(x.qty).toLocaleString('en-IN'))}${num(rateLabel(x.rt))}${num(inr(x.txval))}${num(inr(x.iamt))}${num(inr(x.camt))}${num(inr(x.samt))}${num(inr(x.val))}</tr>`);
  const docs = j.doc_issue.doc_det.length ? j.doc_issue.doc_det[0].docs : [];
  const hsnHead = ['HSN', 'UQC', 'Qty', 'Rate', 'Taxable ₹', 'IGST', 'CGST', 'SGST', 'Total value'];

  view.innerHTML = `
  <div class="page-head"><div><h1>GSTR-1 · ${esc(r.label)}</h1><p>Outward supplies from your issued and paid invoices, laid out as the return's tables. ${r.gstin ? `GSTIN ${esc(r.gstin)}` : '<b>Add your GSTIN in Settings before filing.</b>'}</p></div>
    <div class="actions"><select class="input" id="period" aria-label="Return period" style="width:auto">${periods.map(p => `<option value="${p}" ${p === period ? 'selected' : ''}>${mlabel(p)}</option>`).join('')}</select>
      <a class="btn primary" href="${dl('json')}" download>${icon('download')}JSON for the offline tool</a></div></div>
  ${rateWarn.length ? `<div class="banner bad">${icon('alert')}<span><b>${rateWarn.length} invoice line${rateWarn.length === 1 ? '' : 's'} charged a rate different from the law on the invoice date.</b> Fix them with a credit or debit note before you file.<ul style="margin:6px 0 0;padding-left:18px">${rateWarn.map(w => `<li><a href="#/invoices/${w.invoice_id}">${esc(w.text)}</a></li>`).join('')}</ul></span></div>` : ''}
  ${otherWarn.map(w => `<div class="banner warn">${icon('info')}<span>${w.invoice_id ? `<a href="#/invoices/${w.invoice_id}">${esc(w.text)}</a>` : esc(w.text)}</span></div>`).join('')}
  ${!warn.length ? `<div class="banner">${icon('check')}<span>Every invoice line in ${esc(r.label)} charges the rate in force on its date, and every line has an HSN code.</span></div>` : ''}

  <div class="grid g-4">
    <div class="card kpi"><div class="label">Invoices reported</div><div class="value num">${s.total.count}</div><div class="foot">B2B ${s.b2b.count} · B2C large ${s.b2cl.count} · B2C small ${s.b2cs.count}</div></div>
    <div class="card kpi"><div class="label">Taxable value</div><div class="value num">${inr(s.total.taxable, 0)}</div><div class="foot">invoice value ${inr(s.total.value, 0)}</div></div>
    <div class="card kpi"><div class="label">Tax on outward supplies</div><div class="value num">${inr(s.total.tax, 0)}</div><div class="foot">IGST ${inr(s.total.igst, 0)} · CGST ${inr(s.total.cgst, 0)} · SGST ${inr(s.total.sgst, 0)}</div></div>
    <div class="card kpi"><div class="label">To registered buyers</div><div class="value num">${s.total.taxable ? Math.round(s.b2b.taxable / s.total.taxable * 100) : 0}%</div><div class="foot">of taxable value; they claim it as input tax credit</div></div>
  </div>

  ${SECTIONS.map(([k, title, sub]) => `<div class="card" style="margin-top:16px"><div class="card-h"><h2>${title}</h2><span class="sub">${sub} · ${s[k].count} invoice${s[k].count === 1 ? '' : 's'} · taxable ${inr(s[k].taxable)} · tax ${tax(s[k])}</span><div class="actions"><a class="btn sm" href="${dl(k)}" download>${icon('download')}CSV</a></div></div>
    ${k === 'b2b' ? tbl(['Buyer', 'Invoice', 'Place of supply', 'Rate', 'Taxable ₹', 'Tax ₹', 'Invoice value'], b2bRows, 'No sales to registered buyers this month.')
      : k === 'b2cl' ? tbl(['Invoice', 'Place of supply', 'Rate', 'Taxable ₹', 'IGST', 'Invoice value'], b2clRows, 'No inter-state sale to an unregistered buyer above ₹1 lakh this month.')
      : tbl(['Supply', 'Place of supply', 'Rate', 'Taxable ₹', 'IGST', 'CGST', 'SGST'], b2csRows, 'No other sales to unregistered buyers this month.')}</div>`).join('')}

  <div class="card" style="margin-top:16px"><div class="card-h"><h2>12 · HSN summary, B2B</h2><div class="actions"><a class="btn sm" href="${dl('hsn_b2b')}" download>${icon('download')}CSV</a></div></div>${tbl(hsnHead, hsnRows(j.hsn.hsn_b2b), 'Nothing to report.')}</div>
  <div class="card" style="margin-top:16px"><div class="card-h"><h2>12 · HSN summary, B2C</h2><div class="actions"><a class="btn sm" href="${dl('hsn_b2c')}" download>${icon('download')}CSV</a></div></div>${tbl(hsnHead, hsnRows(j.hsn.hsn_b2c), 'Nothing to report.')}</div>
  <div class="card" style="margin-top:16px"><div class="card-h"><h2>13 · Documents issued</h2><span class="sub">invoice number series, cancelled included</span><div class="actions"><a class="btn sm" href="${dl('docs')}" download>${icon('download')}CSV</a></div></div>
    ${tbl(['From', 'To', 'Total', 'Cancelled', 'Net issued'], docs.map(d => `<tr><td>${esc(d.from)}</td><td>${esc(d.to)}</td>${num(d.totnum)}${num(d.cancel)}${num(d.net_issue)}</tr>`), 'No invoices issued this month.')}</div>
  <p class="small muted" style="margin-top:14px">HSN codes and rates come from each product's official entry. The JSON follows the layout of the GST offline tool's import file and the CSVs its Excel template; open them in the offline tool and check before filing. Not tax advice.</p>`;
  $('#period').onchange = e => { location.hash = '#/returns?period=' + e.target.value; };
}
