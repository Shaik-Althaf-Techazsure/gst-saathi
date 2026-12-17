import {$, $$, api, esc, icon, inr, inrShort, rateLabel, rateTag, fmtDate, statusBadge, columnChart, toast, skeleton} from '../core.js';

export async function render(view, {ctx}) {
  ctx.title('Dashboard', 'Workspace');
  view.innerHTML = skeleton(6);
  const d = await api('/api/dashboard');
  const k = d.kpis, b = d.business;
  const pct = (a, p) => p ? Math.round((a - p) / p * 100) : null;
  const dSales = pct(k.sales_month, k.sales_prev), dGst = pct(k.gst_month, k.gst_prev);
  const deltaHtml = v => v === null ? '<span class="muted">no data last month</span>' : `<span class="delta ${v >= 0 ? 'up' : 'down'}">${v >= 0 ? '▲' : '▼'} ${Math.abs(v)}%</span> vs last month`;
  const score = k.products ? Math.round(k.products_ok / k.products * 100) : 100;
  const issues = d.catalog_alerts.length + d.invoice_flags.length + d.unmapped.length;
  const hour = new Date().getHours();
  const greet = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const excess = d.invoice_flags.reduce((s, f) => s + Math.max(0, f.tax_difference), 0);

  view.innerHTML = `
  ${b.demo ? `<div class="banner">${icon('info')}<span><b>Demo workspace.</b> Saathi Traders is a fictional trader in Nashik with sample customers, products and invoices, so you can try every feature.</span><div class="actions"><a class="btn sm" href="#/settings">Set up my business</a></div></div>` : ''}
  <div class="page-head"><div><h1>${greet}, ${esc(b.name.replace(' (demo)', ''))}</h1><p>${new Date(d.today).toLocaleDateString('en-IN', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'})} · GST rates in force today are applied to everything you do here.</p></div>
    <div class="actions"><a class="btn" href="#/products">${icon('box')}Products</a><a class="btn primary" href="#/invoices/new">${icon('plus')}New invoice</a></div></div>

  <div class="grid g-4">
    <div class="card kpi"><div class="label">Sales this month <span class="muted small">(taxable value)</span></div><div class="value num">${inrShort(k.sales_month)}</div><div class="foot">${deltaHtml(dSales)}</div></div>
    <div class="card kpi"><div class="label">GST collected this month</div><div class="value num">${inrShort(k.gst_month)}</div><div class="foot">${deltaHtml(dGst)} · ${k.invoices_month} invoice${k.invoices_month === 1 ? '' : 's'}</div></div>
    <div class="card kpi"><div class="label">Outstanding receivables</div><div class="value num">${inrShort(k.outstanding)}</div><div class="foot">${k.outstanding_n} unpaid invoice${k.outstanding_n === 1 ? '' : 's'} · <a href="#/invoices?status=issued">View</a></div></div>
    <div class="card kpi"><div class="label">${icon('shield')} GST compliance</div><div class="value num" style="color:${issues ? 'var(--bad)' : 'var(--ok)'}">${issues ? `${issues} issue${issues === 1 ? '' : 's'}` : 'All clear'}</div><div class="foot">${k.products_ok}/${k.products} products in sync with the law${excess ? ` · <b style="color:var(--bad)">${inr(excess, 0)}</b> GST overcharged` : ''}</div></div>
  </div>

  <div class="grid g-21" style="margin-top:16px">
    <div class="card"><div class="card-h"><h2>GST collected</h2><span class="sub">last 6 months · CGST + SGST + IGST on issued and paid invoices</span></div><div class="card-b" id="gstChart"></div></div>
    <div class="card"><div class="card-h"><h2>Compliance center</h2><span class="sub">checked against the law today</span></div>
      <div class="score"><div class="ring ${issues ? 'warn' : ''}" style="--p:${score}"><span>${score}%</span></div><div><b>${score}% of your catalog matches the official rates</b><div class="small muted">Products are linked to entries of the CBIC rate notifications; invoices are audited against the rate in force on their date.</div></div></div>
      <ul class="alerts" id="alerts">${alertsHtml(d)}</ul></div>
  </div>

  <div class="grid g-3" style="margin-top:16px">
    <div class="card"><div class="card-h"><h2>Recent invoices</h2><div class="actions"><a class="btn sm ghost" href="#/invoices">All</a></div></div>
      <div class="table-wrap"><table class="t"><tbody>${d.recent_invoices.map(i => `<tr class="click" data-href="#/invoices/${i.id}"><td><b>${esc(i.number)}</b><div class="sub">${esc(i.customer_name)} · ${fmtDate(i.date)}</div></td><td class="right"><b class="num">${inr(i.total, 0)}</b><div>${statusBadge(i.status)}${i.flagged ? ` <span class="badge bad" title="Rate audit flag">${icon('alert')}</span>` : ''}</div></td></tr>`).join('')}</tbody></table></div></div>
    <div class="card"><div class="card-h"><h2>Sales by GST slab</h2><span class="sub">all issued and paid invoices</span></div><div class="card-b">${slabsHtml(d.slabs)}</div></div>
    <div class="card"><div class="card-h"><h2>Law updates</h2><span class="sub">2026 notifications</span><div class="actions"><a class="btn sm ghost" href="#/changes">Timeline</a></div></div>
      <ul class="alerts">${d.law_updates.map(g => `<li><div class="ic ${g.affects.length ? 'warn' : 'info'}">${icon('clock')}</div><div class="txt"><b>${esc(g.effective_label)} · ${esc(g.notification)}</b><p>${g.items.length} entr${g.items.length === 1 ? 'y' : 'ies'} changed${g.affects.length ? ` · <b style="color:var(--warn)">affects ${g.affects.map(esc).join(', ')}</b>` : ' · none in your catalog'}</p></div></li>`).join('')}</ul></div>
  </div>

  <div class="card" style="margin-top:16px"><div class="card-h"><h2>Recent questions to Saathi</h2><div class="actions"><a class="btn sm" href="#/ask">${icon('chat')}Ask a question</a></div></div>
    <div class="table-wrap"><table class="t"><tbody>${d.recent_activity.length ? d.recent_activity.map(a => `<tr class="click" data-href="#/ask?q=${encodeURIComponent(a.question)}"><td>${esc(a.question)}</td><td class="right nowrap">${a.rate !== null ? rateTag(a.rate) : ''} <span class="badge ${a.status === 'verified' ? 'ok' : 'warn'}">${esc((a.status || '').replace('_', ' '))}</span></td><td class="muted small nowrap right">${fmtDate(a.created_at.slice(0, 10))}</td></tr>`).join('') : '<tr><td class="muted">No questions yet.</td></tr>'}</tbody></table></div></div>`;

  const series = d.series.map(s => ({label: s.month.slice(0, 3), value: s.cgst + s.sgst + s.igst,
    tip: `<b>${esc(s.month)}</b><br>GST ${inr(s.cgst + s.sgst + s.igst, 0)}<br>CGST ${inr(s.cgst, 0)} · SGST ${inr(s.sgst, 0)} · IGST ${inr(s.igst, 0)}<br>Sales ${inr(s.taxable, 0)}`}));
  $('#gstChart').appendChild(columnChart(series));
  $$('tr[data-href]', view).forEach(tr => tr.onclick = () => { location.hash = tr.dataset.href; });
  $$('[data-sync]', view).forEach(btn => btn.onclick = async () => {
    btn.disabled = true;
    await api(`/api/products/${btn.dataset.sync}/sync`, {method: 'POST'});
    toast('Catalog rate updated to the rate in force');
    await ctx.refresh();
    render(view, {ctx});
  });
}

function alertsHtml(d) {
  const out = [];
  d.catalog_alerts.forEach(a => out.push(`<li><div class="ic bad">${icon('alert')}</div><div class="txt"><b>${esc(a.name)}: catalog says ${rateLabel(a.saved_rate)}, law says ${rateLabel(a.current_rate)}</b><p>${esc(a.change_note || '')} (Notification ${esc(a.source || '')}). New invoices use ${rateLabel(a.current_rate)} automatically.</p><button class="btn sm primary" data-sync="${a.id}">Update catalog to ${rateLabel(a.current_rate)}</button></div></li>`));
  d.invoice_flags.forEach(f => out.push(`<li><div class="ic bad">${icon('invoice')}</div><div class="txt"><b>${esc(f.number)} charged ${rateLabel(f.charged)} on ${esc(f.description)}</b><p>The rate on ${esc(f.date)} was ${rateLabel(f.should_be)} (${esc(f.rule)}, from ${esc(f.effective)}). GST ${f.tax_difference > 0 ? 'overcharged' : 'undercharged'}: <b>${inr(Math.abs(f.tax_difference))}</b>. Issue a credit note.</p><a class="btn sm" href="#/invoices/${f.invoice_id}">Open invoice</a></div></li>`));
  d.unmapped.forEach(p => out.push(`<li><div class="ic warn">${icon('link')}</div><div class="txt"><b>${esc(p.name)} isn't linked to an official entry</b><p>Link it so its rate is checked and updated when the law changes.</p><a class="btn sm" href="#/products/${p.id}">Link entry</a></div></li>`));
  if (!out.length) out.push(`<li><div class="ic ok">${icon('check')}</div><div class="txt"><b>Everything matches the rates in force</b><p>Your catalog and invoices follow the current notifications.</p></div></li>`);
  return out.join('');
}

function slabsHtml(slabs) {
  if (!slabs.length) return '<p class="muted">No invoices yet.</p>';
  const max = Math.max(...slabs.map(s => s.taxable), 1);
  return slabs.map(s => `<div class="hbar" title="${rateLabel(s.rate)}: sales ${inr(s.taxable, 0)}, GST ${inr(s.gst, 0)}"><div>${rateTag(s.rate)}</div><div class="track"><div class="fill" style="width:${(s.taxable / max * 100).toFixed(1)}%"></div></div><div class="v">${inrShort(s.taxable)}</div></div>`).join('') +
    `<table class="t" style="margin-top:10px"><thead><tr><th>Slab</th><th class="right">Sales</th><th class="right">GST</th></tr></thead><tbody>${slabs.map(s => `<tr><td>${rateLabel(s.rate)}</td><td class="right num">${inr(s.taxable, 0)}</td><td class="right num">${inr(s.gst, 0)}</td></tr>`).join('')}</tbody></table>`;
}
