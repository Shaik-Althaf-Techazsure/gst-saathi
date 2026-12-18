// Check a supplier's bill: photo -> the model reads it -> the person corrects the reading -> every line is checked
// against the GST rate in force on the bill's date -> a credit-note request to send the supplier.
import {$, $$, api, esc, icon, inr, fmtDate, rateTag, rateLabel, toast, waLink} from '../core.js';

const SAMPLES = [['a4', 'Printed invoice'], ['thermal', 'Shop receipt'], ['plain', 'Billing-app bill']];
const VERDICT = {
  ok: ['ok', 'check', 'Right rate'], over: ['bad', 'alert', 'Overcharged'], under: ['warn', 'alert', 'Undercharged'],
  unknown: ['', 'info', 'No entry matched'],
};
let photo = null, reading = null;

async function toDataUrl(blob) {
  const bmp = await createImageBitmap(blob, {imageOrientation: 'from-image'}).catch(() => createImageBitmap(blob));
  const k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', 0.88);
}

const blankBill = () => ({seller: '', seller_gstin: '', buyer_gstin: '', invoice_no: '', date: '', tax_type: null,
  lines: [{description: '', hsn: '', taxable: null, rate: null}]});

export async function render(view, {ctx}) {
  ctx.title('Check a bill', 'Business');
  const h = ctx.health || await api('/health').catch(() => ({}));
  const canRead = !!h.vision;
  view.innerHTML = `<div class="page-head"><div><h1>Check a supplier's bill</h1><p>Take a photo of a purchase bill. GST Saathi's own model reads it, checks every line against the GST rate in force on the bill's date, and drafts what to ask the supplier to correct before you claim input tax credit.</p></div></div>
    ${canRead ? '' : `<div class="banner warn">${icon('info')}<span>Reading photos needs the model loaded with vision (VISION=1). You can type the bill's lines below and check them.</span></div>`}
    <div class="grid g-21">
      <div class="card"><div class="card-h"><b>1. Photo of the bill</b><span class="sub">A flat, well-lit photo of the whole bill reads best.</span></div>
        <div class="card-b stack">
          <div class="bill-photo" id="preview">${icon('camera')}<span>No photo yet</span></div>
          <div class="bill-actions">
            <label class="btn primary">${icon('camera')}Take a photo<input type="file" id="cam" accept="image/*" capture="environment" hidden></label>
            <label class="btn">${icon('upload')}Upload<input type="file" id="file" accept="image/jpeg,image/png,image/webp" hidden></label>
            <span class="muted small">or try a sample (demo):</span>
            ${SAMPLES.map(([k, label]) => `<button class="btn sm" data-sample="${k}">${label}</button>`).join('')}
          </div>
          <div class="bill-actions"><button class="btn primary" id="read" disabled>${icon('scan')}Read the bill</button>
            <button class="btn ghost" id="manual">${icon('plus')}Type the lines instead</button>
            <span id="readStatus" class="small muted"></span></div>
        </div></div>
      <div class="card"><div class="card-h"><b>What it checks</b></div><div class="card-b small stack" style="gap:10px">
        <div>${icon('scan', 'inline')} <b>Reads the bill</b> with the same 2-billion-parameter model that answers your questions: seller, GSTIN, date and every item with its GST rate.</div>
        <div>${icon('shield', 'inline')} <b>Checks each item</b> against the official rate notifications, on the bill's own date, and shows which entry it relied on.</div>
        <div>${icon('alert', 'inline')} <b>Flags</b> rates from the abolished 12% and 28% slabs, rates changed in 2026, a seller GSTIN that fails its check digit, and IGST charged on a sale within your state.</div>
        <div>${icon('send', 'inline')} <b>Drafts the message</b> asking the supplier for a credit note. You send it yourself.</div>
        <div class="muted">On 120 test bills photographed like phone pictures, it finds the rate in force for 94% of lines: see the bill-check results in the model card.</div>
      </div></div>
    </div>
    <div id="review"></div><div id="result"></div>`;

  const show = async blob => {
    photo = await toDataUrl(blob);
    $('#preview').innerHTML = `<img src="${photo}" alt="Photo of the bill">`;
    $('#read').disabled = !canRead;
    $('#result').innerHTML = '';
    if (canRead) $('#read').click();
  };
  $('#cam').onchange = e => e.target.files[0] && show(e.target.files[0]);
  $('#file').onchange = e => e.target.files[0] && show(e.target.files[0]);
  $$('[data-sample]').forEach(b => b.onclick = async () => show(await (await fetch(`/static/samples/bill_${b.dataset.sample}.jpg`)).blob()));
  $('#manual').onclick = () => { reading = {bill: blankBill(), seconds: null, warnings: []}; review(ctx); };
  $('#read').onclick = async () => {
    if (!photo) return;
    $('#read').disabled = true;
    const t0 = Date.now();
    const tick = setInterval(() => { $('#readStatus').textContent = `Reading the bill… ${Math.round((Date.now() - t0) / 1000)} s (about half a minute on a small GPU)`; }, 500);
    try {
      reading = await api('/api/bills/read', {method: 'POST', body: {image: photo}});
      if (!reading.read_ok) toast('No item lines could be read. Type them in, or try a sharper photo.', 'bad');
      if (!reading.bill.lines.length) reading.bill.lines = blankBill().lines;
      review(ctx);
    } catch (e) { toast(e.message, 'bad'); }
    finally { clearInterval(tick); $('#readStatus').textContent = ''; $('#read').disabled = false; }
  };
}

function review(ctx) {
  const b = reading.bill;
  const row = (ln, i) => `<tr>
    <td><input class="input" data-f="description" data-i="${i}" value="${esc(ln.description)}" placeholder="Item as on the bill" aria-label="Item"></td>
    <td style="width:120px"><input class="input" data-f="hsn" data-i="${i}" value="${esc(ln.hsn || '')}" inputmode="numeric" placeholder="—" aria-label="HSN"></td>
    <td style="width:150px"><input class="input right" data-f="taxable" data-i="${i}" value="${ln.taxable ?? ''}" inputmode="decimal" aria-label="Taxable value">${ln.rate_note && ln.rate_note.startsWith('taxable') ? `<div class="sub" title="The value read did not fit the quantity, unit price and GST amount">${esc(ln.rate_note)}</div>` : ''}</td>
    <td style="width:100px"><input class="input right" data-f="rate" data-i="${i}" value="${ln.rate ?? ''}" inputmode="decimal" aria-label="GST %">${ln.rate_note && !ln.rate_note.startsWith('taxable') ? `<div class="sub" title="The printed rate did not fit the tax amount">${esc(ln.rate_note)}</div>` : ''}</td>
    <td style="width:44px"><button class="btn ghost sm" data-del="${i}" aria-label="Remove line">${icon('x')}</button></td></tr>`;
  $('#review').innerHTML = `<div class="card" style="margin-top:18px"><div class="card-h"><b>2. Check what was read</b><span class="sub">${reading.seconds ? `Read by the model in ${reading.seconds} s. ` : ''}Correct anything misread, then check every line.</span></div>
    <div class="card-b"><div class="form-grid bill-head">
      <label>Seller<input class="input" id="b_seller" value="${esc(b.seller || '')}"></label>
      <label>Seller GSTIN<input class="input" id="b_gstin" value="${esc(b.seller_gstin || '')}" maxlength="15" style="text-transform:uppercase"></label>
      <label>Invoice no.<input class="input" id="b_no" value="${esc(b.invoice_no || '')}"></label>
      <label>Invoice date<input class="input" type="date" id="b_date" value="${esc(b.date || '')}"></label>
      <label>Tax charged<select class="input" id="b_tt"><option value="">Not shown</option><option ${b.tax_type === 'CGST+SGST' ? 'selected' : ''}>CGST+SGST</option><option ${b.tax_type === 'IGST' ? 'selected' : ''}>IGST</option></select></label>
      <label>Billed to GSTIN<input class="input" id="b_buyer" value="${esc(b.buyer_gstin || '')}" maxlength="15" style="text-transform:uppercase"></label>
    </div></div>
    <div class="table-wrap"><table class="t bill-lines"><thead><tr><th>Item</th><th>HSN</th><th class="right">Taxable value ₹</th><th class="right">GST %</th><th></th></tr></thead>
      <tbody>${b.lines.map(row).join('')}</tbody></table></div>
    <div class="card-b bill-actions" style="border-top:1px solid var(--line-2)"><button class="btn" id="addLine">${icon('plus')}Add a line</button>
      <span class="muted small" id="checkStatus"></span>
      <button class="btn primary" id="check" style="margin-left:auto">${icon('shield')}Check every line</button></div></div>`;
  const num = v => { const s = String(v ?? '').replace(/[₹,%\s]/g, ''); return s === '' || isNaN(+s) ? null : +s; };
  $$('[data-f]').forEach(inp => inp.oninput = () => {
    const ln = b.lines[+inp.dataset.i], f = inp.dataset.f;
    ln[f] = f === 'taxable' || f === 'rate' ? num(inp.value) : inp.value;
  });
  const syncHead = () => Object.assign(b, {seller: $('#b_seller').value.trim() || null,
    seller_gstin: $('#b_gstin').value.trim().toUpperCase() || null, invoice_no: $('#b_no').value.trim() || null,
    date: $('#b_date').value || null, tax_type: $('#b_tt').value || null, buyer_gstin: $('#b_buyer').value.trim().toUpperCase() || null});
  $$('[data-del]').forEach(x => x.onclick = () => { syncHead(); b.lines.splice(+x.dataset.del, 1); if (!b.lines.length) b.lines = blankBill().lines; review(ctx); });
  $('#addLine').onclick = () => { syncHead(); b.lines.push({description: '', hsn: '', taxable: null, rate: null}); review(ctx); };
  $('#check').onclick = async () => {
    syncHead();
    const lines = b.lines.filter(l => (l.description || '').trim().length >= 2)
      .map(l => ({description: l.description.trim(), hsn: (l.hsn || '').trim() || null, taxable: l.taxable, rate: l.rate}));
    if (!lines.length) { toast('Add at least one item line', 'bad'); return; }
    $('#check').disabled = true;
    $('#checkStatus').textContent = `Checking ${lines.length} line${lines.length === 1 ? '' : 's'}…`;
    try { result(await api('/api/bills/check', {method: 'POST', body: {...b, lines}})); }
    catch (e) { toast(e.message, 'bad'); }
    finally { $('#check').disabled = false; $('#checkStatus').textContent = ''; }
  };
  $('#review').scrollIntoView({behavior: 'smooth', block: 'start'});
}

function result(res) {
  const s = res.summary, when = res.as_of ? fmtDate(res.as_of) : 'today';
  const warn = res.warnings.map(w => `<div class="banner ${w.kind === 'date' ? 'warn' : 'bad'}">${icon('alert')}<span>${esc(w.text)}</span></div>`).join('');
  const rows = res.bill.lines.map((ln, i) => {
    const r = res.lines[i], [cls, ic, label] = VERDICT[r.verdict], e = r.entry;
    const diff = r.difference ? ` ${inr(Math.abs(r.difference))}` : '';
    return `<tr><td><b>${esc(ln.description)}</b><div class="sub">${ln.hsn ? `HSN ${esc(ln.hsn)}` : 'No HSN'}${ln.taxable ? ` · taxable ${inr(ln.taxable)}` : ''}</div></td>
      <td><span class="badge ${cls}">${icon(ic)}${label}${r.verdict === 'over' || r.verdict === 'under' ? diff : ''}</span>${r.note ? `<div class="sub" style="margin-top:4px">${esc(r.note)}</div>` : ''}</td>
      <td class="right nowrap">${r.charged === null ? '<span class="muted">—</span>' : rateLabel(r.charged)}</td>
      <td class="right nowrap">${r.law_rate === null ? '—' : rateTag(r.law_rate)}</td>
      <td style="min-width:260px;max-width:440px">${e ? `<span class="clamp">${esc(e.description)}</span><div class="sub">HSN ${esc(e.hsn)} · ${esc(e.schedule_label)}, S. No. ${esc(e.sno)} · Notification ${esc(e.source)}${e.change_note ? ` · <b>${esc(e.change_note)}</b>` : ''}</div>${r.status === 'chosen' ? `<div class="sub" style="margin-top:4px">${icon('info')} Picked by GST Saathi from the three closest entries, since its answer matched none: check it.</div>` : ''}` : `<span class="muted">${r.candidates && r.candidates.length ? 'Not sure which of these applies:' : 'No official entry matched with confidence.'}</span>${(r.candidates || []).map(c => `<div class="sub" style="margin-top:4px">${rateTag(c.law_rate)} ${esc(c.description.length > 110 ? c.description.slice(0, 110) + '…' : c.description)} · HSN ${esc(c.hsn)} · ${esc(c.schedule_label)}, S. No. ${esc(c.sno)}</div>`).join('')} <div class="sub" style="margin-top:4px"><a href="#/rates?q=${encodeURIComponent(ln.hsn || ln.description)}">Look it up in the rate table</a></div>`}
        ${r.answer ? `<details class="small"><summary>Saathi's answer</summary><div class="answer-text">${esc(r.answer)}</div></details>` : ''}</td></tr>`;
  }).join('');
  $('#result').innerHTML = `<div class="grid g-4 bill-kpis" style="margin:18px 0 16px">
      <div class="card kpi"><div class="label">Lines checked</div><div class="value num">${s.lines}</div><div class="foot">at the rates in force on ${esc(when)}</div></div>
      <div class="card kpi"><div class="label">${icon('check')} Right rate</div><div class="value num" style="color:var(--ok)">${s.ok}</div><div class="foot">${s.unknown ? `${s.unknown} could not be matched` : 'matched to an official entry'}</div></div>
      <div class="card kpi"><div class="label">${icon('alert')} Wrong rate</div><div class="value num" style="color:${s.over + s.under ? 'var(--bad)' : 'var(--ok)'}">${s.over + s.under}</div><div class="foot">${s.over} overcharged · ${s.under} undercharged</div></div>
      <div class="card kpi"><div class="label">Excess GST on this bill</div><div class="value num" style="color:${s.overcharged ? 'var(--bad)' : 'var(--ok)'}">${inr(s.overcharged)}</div><div class="foot">${s.undercharged ? `${inr(s.undercharged)} undercharged` : 'to recover by credit note'}</div></div></div>
    ${warn}
    <div class="card"><div class="card-h"><b>3. Line by line</b><span class="sub">${res.model ? 'Each line answered by the adapted model and verified against the official table.' : 'The model is not loaded: each line was matched by table search.'}</span></div>
      <div class="table-wrap"><table class="t"><thead><tr><th>Item on the bill</th><th>Verdict</th><th class="right">Charged</th><th class="right">Law on ${esc(when)}</th><th>Official entry</th></tr></thead><tbody>${rows}</tbody></table></div></div>
    ${res.credit_note ? `<div class="card" style="margin-top:18px"><div class="card-h"><b>4. Ask the supplier to correct it</b><span class="sub">Review and send it yourself; nothing is sent from GST Saathi.</span>
        <div class="actions"><button class="btn sm" id="cnCopy">${icon('copy')}Copy</button>${navigator.share ? `<button class="btn sm" id="cnShare">${icon('share')}Share</button>` : ''}<a class="btn sm" id="cnWa" target="_blank" rel="noopener">${icon('send')}WhatsApp</a></div></div>
      <div class="card-b"><textarea class="input" id="cnText" rows="${Math.min(16, res.credit_note.split('\n').length + 1)}">${esc(res.credit_note)}</textarea></div></div>` :
      (s.over + s.under ? '' : `<div class="banner" style="margin-top:18px">${icon('check')}<span>Every line carries the rate in force on ${esc(when)}${res.warnings.length ? ', but see the warnings above' : ''}.</span></div>`)}`;
  if (res.credit_note) {
    const text = () => $('#cnText').value;
    const setWa = () => { $('#cnWa').href = waLink(text()); };
    setWa();
    $('#cnText').oninput = setWa;
    $('#cnCopy').onclick = async () => { try { await navigator.clipboard.writeText(text()); toast('Copied'); } catch { toast('Select the text and copy it', 'bad'); } };
    if ($('#cnShare')) $('#cnShare').onclick = () => navigator.share({title: 'GST correction request', text: text()}).catch(() => {});
  }
  $('#result').scrollIntoView({behavior: 'smooth', block: 'start'});
}
