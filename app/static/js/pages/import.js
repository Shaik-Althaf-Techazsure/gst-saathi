import {$, $$, api, esc, icon, inr, fmtDate, rateTag, rateLabel, toast} from '../core.js';

// A fictional item list, as exported from a billing program before the 2025-26 rate changes.
const SAMPLE = `Name of Item,HSN/SAC,GST Rate,Rate,Unit
Retreaded tractor tyre 13.6-28,4012,18%,9800,pcs
Isabgol husk 100g,1211,5%,95,pkt
Amul Ghee 1 Ltr,0405,12%,610,ltr
Toothpaste 150g,3306,18%,105,pcs
Split AC 1.5 ton,8415,28%,36500,pcs
Portland cement 50kg,2523,28%,380,bag
Exercise notebook 172 pages,4820,12%,45,pcs
Cigarettes pack of 20,2402,28%,340,pkt
Cold drink 600ml,2202,28%,40,btl
Basmati rice 25kg bag,1006,5%,2450,bag
Agarbati 100 sticks,3307,5%,60,box
Bicycle 26 inch,8712,12%,6200,pcs
Kaju 250g,0801,5%,290,pkt
LED bulb 9W,8539,18%,99,pcs
Paneer 200g,0406,5%,90,pkt
Chocolate bar 40g,1806,18%,50,pcs`;

const HEAD = [  // header patterns, checked in this order
  ['hsn', /hsn|sac/i], ['rate', /gst|tax|igst/i], ['name', /name|item|product|description|particular/i],
  ['price', /price|mrp|rate|selling|amount/i], ['unit', /unit|uom|per/i], ['sku', /sku|code|part/i]];

function parseCsv(text) {
  const rows = [];
  let row = [], cell = '', q = false;
  const delim = (text.split('\n')[0].match(/\t/g) || []).length > (text.split('\n')[0].match(/,/g) || []).length ? '\t' : ',';
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c; }
    else if (c === '"') q = true;
    else if (c === delim) { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.filter(r => r.some(x => x.trim()));
}

function toItems(text) {
  const rows = parseCsv(text.trim());
  if (!rows.length) return {items: [], cols: {}};
  const cols = {};
  rows[0].forEach((h, i) => { const f = HEAD.find(([k, re]) => !(k in cols) && re.test(h)); if (f) cols[f[0]] = i; });
  const hasHeader = 'name' in cols;
  if (!hasHeader) Object.assign(cols, {name: 0, hsn: 1, rate: 2, price: 3, unit: 4});
  const num = v => { const s = String(v ?? '').replace(/[%₹,\s]/g, ''); if (/^(nil|exempt(ed)?|0)$/i.test(s)) return 0; return s === '' || isNaN(+s) ? null : +s; };
  const items = rows.slice(hasHeader ? 1 : 0).map(r => ({
    name: (r[cols.name] || '').trim().slice(0, 160), hsn: cols.hsn !== undefined ? (r[cols.hsn] || '').trim() || null : null,
    rate: cols.rate !== undefined ? num(r[cols.rate]) : null, price: cols.price !== undefined ? num(r[cols.price]) : null,
    unit: cols.unit !== undefined ? (r[cols.unit] || '').trim().slice(0, 12) || null : null,
    sku: cols.sku !== undefined ? (r[cols.sku] || '').trim().slice(0, 40) || null : null,
  })).filter(x => x.name);
  return {items, cols};
}

const STATUS = {
  ok: ['ok', 'check', 'Matches the law'], suggested: ['brand', 'info', 'Confirm the entry'],
  rate_wrong: ['bad', 'alert', 'Wrong rate today'], check_hsn: ['warn', 'alert', 'Check HSN'], no_match: ['warn', 'alert', 'No entry found'],
};

function status(r, e) {
  if (!e) return 'no_match';
  if (r.rate !== null && r.rate !== undefined && Math.abs(r.rate - e.gst_rate) > 1e-9) return 'rate_wrong';
  if (r.hsn && r.hsn.replace(/\D/g, '').length >= 4 && !e.hsn.replace(/\D/g, '').includes(r.hsn.replace(/\D/g, '').slice(0, 4))) return 'check_hsn';
  if (!r.hsn && (r.rate === null || r.rate === undefined)) return 'suggested';
  return 'ok';
}

function impact(r, e) {
  if (!e || r.rate === null || r.rate === undefined || r.rate === e.gst_rate) return '';
  const per = r.price ? r.price * (r.rate - e.gst_rate) / 100 : null;
  const over = r.rate > e.gst_rate;
  return `<div class="small" style="color:${over ? 'var(--bad)' : 'var(--warn)'}">${over ? 'Overcharging customers' : 'Undercharging: GST due from you'}${per ? ` · ${inr(Math.abs(per))} per ${esc(r.unit || 'unit')}` : ''}</div>`;
}

export async function render(view, {ctx, params}) {
  ctx.title('Import items', 'Products');
  view.innerHTML = `<div class="page-head"><div><h1>Import your item list</h1><p>Paste or upload the item list from Tally, Vyapar, Busy or Excel. GST Saathi links every item to its entry in the official rate notifications and shows which items carry the wrong GST rate today.</p></div>
    <div class="actions"><a class="btn" href="#/products">Back to products</a></div></div>
    <div class="card"><div class="card-h"><b>1. Your items</b><span class="sub">CSV or tab-separated, with a header row. Columns are recognised by name: item name, HSN/SAC, GST rate, price (Rate, MRP), unit, SKU.</span></div>
      <div class="card-b stack"><textarea class="input" id="csv" rows="8" spellcheck="false" style="font-family:var(--mono, ui-monospace, monospace);font-size:12.5px" placeholder="Name of Item,HSN/SAC,GST Rate,Rate,Unit&#10;Amul Ghee 1 Ltr,0405,12%,610,ltr"></textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><label class="btn">${icon('upload')}Upload CSV<input type="file" id="file" accept=".csv,.txt,.tsv,text/csv" hidden></label>
          <button class="btn" id="sample">Load sample list (demo)</button><span class="muted small" id="parsed"></span>
          <button class="btn primary" id="check" style="margin-left:auto">${icon('shield')}Check against the law</button></div></div></div>
    <div id="result"></div>`;
  const ta = $('#csv');
  const showParsed = () => { const {items, cols} = toItems(ta.value); $('#parsed').textContent = items.length ? `${items.length} item${items.length === 1 ? '' : 's'} · columns found: ${Object.keys(cols).join(', ')}` : ''; };
  ta.oninput = showParsed;
  $('#sample').onclick = () => { ta.value = SAMPLE; showParsed(); };
  $('#file').onchange = async e => { const f = e.target.files[0]; if (f) { ta.value = await f.text(); showParsed(); } };
  $('#check').onclick = async () => {
    const {items} = toItems(ta.value);
    if (!items.length) { toast('Paste or upload your item list first', 'bad'); return; }
    if (items.length > 500) { toast('Up to 500 items at a time', 'bad'); return; }
    $('#check').disabled = true;
    try { showResult(await api('/api/products/import/check', {method: 'POST', body: {rows: items}}), ctx); }
    catch (e) { toast(e.message, 'bad'); }
    finally { $('#check').disabled = false; }
  };
  if (params?.get('sample')) { ta.value = SAMPLE; showParsed(); $('#check').click(); }
}

function showResult(res, ctx) {
  const rows = res.rows;
  const pick = rows.map(r => r.candidates.length ? 0 : -1);
  const take = rows.map(r => !r.exists && r.candidates.length > 0);
  const draw = () => {
    const st = rows.map((r, i) => status(r, r.candidates[pick[i]]));
    const n = k => st.filter(s => s === k).length;
    const over = rows.reduce((a, r, i) => { const e = r.candidates[pick[i]]; return a + (e && r.rate > e.gst_rate ? 1 : 0); }, 0);
    const under = n('rate_wrong') - over;
    const sel = take.filter(Boolean).length;
    $('#result').innerHTML = `<div class="grid g-4" style="margin:18px 0 16px">
      <div class="card kpi"><div class="label">Items checked</div><div class="value num">${rows.length}</div><div class="foot">against the rates in force on ${esc(fmtDate(res.as_of))}</div></div>
      <div class="card kpi"><div class="label">${icon('check')} Match the law</div><div class="value num" style="color:var(--ok)">${n('ok')}</div><div class="foot">${n('suggested')} more to confirm</div></div>
      <div class="card kpi"><div class="label">${icon('alert')} Wrong GST rate today</div><div class="value num" style="color:${n('rate_wrong') ? 'var(--bad)' : 'var(--ok)'}">${n('rate_wrong')}</div><div class="foot">${over} overcharging · ${under} undercharging</div></div>
      <div class="card kpi"><div class="label">Need a look</div><div class="value num">${n('check_hsn') + n('no_match')}</div><div class="foot">${n('check_hsn')} HSN differs · ${n('no_match')} not found</div></div></div>
    <div class="card"><div class="card-h"><b>2. Review</b><span class="sub">Each item is linked to the closest official entry; change it where needed. Rates, HSN and notifications come from the official table.</span></div>
    <div class="table-wrap"><table class="t"><thead><tr><th style="width:34px"></th><th>Your item</th><th class="right">Your GST</th><th>Official entry</th><th class="right">Law today</th><th>Status</th></tr></thead><tbody>` +
      rows.map((r, i) => {
        const e = r.candidates[pick[i]], [cls, ic, label] = STATUS[st[i]];
        const opts = r.candidates.map((c, j) => `<option value="${j}" ${j === pick[i] ? 'selected' : ''}>${esc(c.hsn)} · ${esc(c.rate_label)} · ${esc(c.description.slice(0, 90))}</option>`).join('') + `<option value="-1" ${pick[i] === -1 ? 'selected' : ''}>Leave unlinked</option>`;
        return `<tr><td><input type="checkbox" data-take="${i}" ${take[i] ? 'checked' : ''} ${r.exists ? 'disabled title="Already in your catalog"' : ''}></td>
          <td><b>${esc(r.name)}</b><div class="sub">${r.hsn ? `HSN ${esc(r.hsn)}` : 'No HSN'}${r.price ? ` · ${inr(r.price)}${r.unit ? ' per ' + esc(r.unit) : ''}` : ''}${r.exists ? ' · already in catalog' : ''}</div></td>
          <td class="right nowrap">${r.rate === null || r.rate === undefined ? '<span class="muted">—</span>' : rateLabel(r.rate)}</td>
          <td style="min-width:300px;max-width:420px">${r.candidates.length ? `<select class="input" data-pick="${i}" style="font-size:12.5px;padding:6px 8px">${opts}</select>${e ? `<div class="sub" style="margin-top:4px">${esc(e.schedule_label)}, S. No. ${esc(e.sno)} · ${esc(e.source)}${e.change_note ? ` · <b>${esc(e.change_note)}</b>` : ''}</div>` : ''}` : '<span class="muted">No official entry matched this name</span>'}</td>
          <td class="right nowrap">${e ? rateTag(e.gst_rate) : '—'}</td>
          <td><span class="badge ${cls}">${icon(ic)}${label}</span>${impact(r, e)}</td></tr>`;
      }).join('') + `</tbody></table></div>
    <div class="card-b" style="display:flex;gap:10px;align-items:center;border-top:1px solid var(--line-2)"><span class="muted small">Imported items are saved at the official rate in force today and stay linked to their entry, so future rate changes are flagged on the dashboard.</span>
      <button class="btn primary" id="doImport" style="margin-left:auto" ${sel ? '' : 'disabled'}>${icon('plus')}Import ${sel} item${sel === 1 ? '' : 's'}</button></div></div>`;
    $$('[data-pick]').forEach(s => s.onchange = () => { pick[+s.dataset.pick] = +s.value; draw(); });
    $$('[data-take]').forEach(c => c.onchange = () => { take[+c.dataset.take] = c.checked; draw(); });
    $('#doImport').onclick = async () => {
      const body = {rows: rows.map((r, i) => take[i] ? {name: r.name, sku: r.sku, unit: r.unit || 'pcs', price: r.price || 0,
        entry_id: pick[i] >= 0 ? r.candidates[pick[i]].entry_id : null,
        notes: r.rate !== null && r.rate !== undefined ? `Imported; was billed at ${rateLabel(r.rate)}` : 'Imported'} : null).filter(Boolean)};
      try {
        const out = await api('/api/products/import', {method: 'POST', body});
        toast(`Imported ${out.added} item${out.added === 1 ? '' : 's'}${out.skipped.length ? `, ${out.skipped.length} already in catalog` : ''}`);
        ctx.refresh(); location.hash = '#/products';
      } catch (e) { toast(e.message, 'bad'); }
    };
  };
  draw();
  $('#result').scrollIntoView({behavior: 'smooth', block: 'start'});
}
