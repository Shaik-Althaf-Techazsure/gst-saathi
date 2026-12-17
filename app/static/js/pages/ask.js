import {$, $$, api, esc, icon, rateLabel, rateTag, fmtDate, toast, waLink, drawer, entryPicker, closeLayer} from '../core.js';
import {productForm} from './products.js';

const EXAMPLES = ['Retreaded tractor tyres ka GST?', 'रीट्रेडेड ट्रैक्टर टायर पर अभी कितना GST है?', 'நெய்க்கு GST எவ்வளவு?', 'সোলার ওয়াটার হিটারে GST কত?', 'Isabgol ke beej pe GST?', 'Biris par ab kitna GST hai?', 'GST on vacuum cleaners', 'HSN 8508 GST rate'];
const thread = JSON.parse(sessionStorage.getItem('saathi-thread') || '[]');
const persist = () => sessionStorage.setItem('saathi-thread', JSON.stringify(thread.slice(-30)));

export async function render(view, {ctx, params}) {
  ctx.title('Ask Saathi', 'Workspace');
  const model = ctx.health?.model_loaded ? (ctx.health.adapter ? `GST Saathi ${ctx.version || 'v3'}, adapted with Adaption` : 'base model') : 'official table only';
  view.innerHTML = `<div class="chat">
    <div class="card thread"><div class="card-h"><h2>Ask Saathi</h2><span class="sub">${esc(model)} · every answer is checked against the official rate table</span><div class="actions"><button class="btn sm ghost" id="clearT">Clear</button></div></div>
      <div class="msgs" id="msgs"></div>
      <form class="composer" id="askForm"><input class="input" id="q" placeholder="Ask in English, Hinglish or any of 12 Indian languages: “Amul ghee pe GST kitna hai?”" maxlength="500" autocomplete="off">
        <select class="input" id="lang" aria-label="Voice language"><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option><option value="ta-IN">தமிழ்</option><option value="bn-IN">বাংলা</option><option value="mr-IN">मराठी</option><option value="te-IN">తెలుగు</option><option value="gu-IN">ગુજરાતી</option><option value="kn-IN">ಕನ್ನಡ</option><option value="ml-IN">മലയാളം</option><option value="pa-IN">ਪੰਜਾਬੀ</option><option value="or-IN">ଓଡ଼ିଆ</option><option value="as-IN">অসমীয়া</option><option value="ur-IN">اردو</option></select>
        <button type="button" class="icon-btn" id="mic" title="Speak your question" aria-label="Speak your question">${icon('mic')}</button>
        <button class="btn primary" id="send">${icon('send')}Ask</button></form></div>
    <div class="card"><div class="card-h"><h2>Recent questions</h2></div><div class="history" id="hist"></div></div></div>`;
  drawThread(ctx);
  loadHistory();
  const q = $('#q'), form = $('#askForm');
  form.onsubmit = async e => {
    e.preventDefault();
    const text = q.value.trim();
    if (text.length < 2) return;
    q.value = '';
    thread.push({role: 'user', text}); thread.push({role: 'pending'}); drawThread(ctx);
    $('#send').disabled = true;
    try {
      const d = await api('/api/ask', {method: 'POST', body: {question: text}});
      thread.pop(); thread.push({role: 'bot', d});
    } catch (err) { thread.pop(); thread.push({role: 'error', text: err.message}); }
    persist(); drawThread(ctx); loadHistory(); $('#send').disabled = false; q.focus();
  };
  $('#clearT').onclick = () => { thread.length = 0; persist(); drawThread(ctx); };
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition, mic = $('#mic');
  if (!SR) { mic.hidden = true; $('#lang').hidden = true; }
  else mic.onclick = () => {
    const rec = new SR(); rec.lang = $('#lang').value; rec.interimResults = false;
    mic.classList.add('on');
    rec.onresult = ev => { q.value = ev.results[0][0].transcript; form.requestSubmit(); };
    rec.onend = rec.onerror = () => mic.classList.remove('on');
    rec.start();
  };
  if (params.get('q')) { q.value = params.get('q'); history.replaceState(null, '', '#/ask'); form.requestSubmit(); }
  else q.focus();
}

function drawThread(ctx) {
  const box = $('#msgs');
  if (!box) return;
  if (!thread.length) {
    box.innerHTML = `<div class="hero-ask"><div class="logo">₹</div><h2 style="font-size:18px">What GST applies to your goods?</h2><p>Ask in plain words, Hinglish or any of 12 Indian languages, typed or spoken. Saathi finds the official rate entries (writing an English search for questions in Indian scripts), answers from them in your language, and the app checks the answer before showing it.</p>
      <div class="chips" style="justify-content:center">${EXAMPLES.map(x => `<button class="chip" data-ex="${esc(x)}">${esc(x)}</button>`).join('')}</div></div>`;
    $$('[data-ex]', box).forEach(b => b.onclick = () => { $('#q').value = b.dataset.ex; $('#askForm').requestSubmit(); });
    return;
  }
  box.innerHTML = thread.map((m, i) => m.role === 'user' ? `<div class="msg user">${esc(m.text)}</div>`
    : m.role === 'pending' ? `<div class="msg bot"><div class="answer"><div class="head"><span class="typing"><span></span><span></span><span></span></span><span class="muted">Reading the official entries and checking the answer…</span></div></div></div>`
    : m.role === 'error' ? `<div class="msg bot"><div class="banner bad">${icon('alert')}<span>${esc(m.text)}</span></div></div>`
    : `<div class="msg bot">${answerCard(m.d, i, m.fb)}</div>`).join('');
  box.scrollTop = box.scrollHeight;
  $$('[data-copy]', box).forEach(b => b.onclick = () => { const d = thread[Number(b.dataset.copy)].d; navigator.clipboard.writeText(shareText(d)).then(() => toast('Copied')); });
  $$('[data-add]', box).forEach(b => b.onclick = () => {
    const d = thread[Number(b.dataset.add)].d, e = d.verified_entry || d.suggested_entry;
    productForm({name: '', entry: e}, ctx, null, () => toast('Added to your catalog'));
  });
  $$('[data-calc]', box).forEach(b => b.onclick = () => { location.hash = `#/calculator?rate=${b.dataset.calc}`; });
  $$('[data-right]', box).forEach(b => b.onclick = async () => {
    const m = thread[Number(b.dataset.right)], d = m.d, e = d.verified_entry || d.suggested_entry;
    await api('/api/feedback', {method: 'POST', body: {question: d.question, answer: d.answer, status: d.status, shown_entry_id: e?.entry_id, verdict: 'correct'}});
    m.fb = 'correct'; persist(); drawThread(ctx); toast('Thanks. Confirmed answers become training data for the next model.');
  });
  $$('[data-wrong]', box).forEach(b => b.onclick = () => reportWrong(thread[Number(b.dataset.wrong)], ctx));
}

function reportWrong(m, ctx) {
  const d = m.d, shown = d.verified_entry || d.suggested_entry;
  let pick = null;
  const dr = drawer({title: 'Report a wrong answer',
    body: `<p class="muted" style="margin-top:0">Question: <b>${esc(d.question)}</b><br>Saathi said ${rateLabel(shownRate(d))}${shown ? ` from “${esc(shown.description.slice(0, 90))}”` : ''}.</p>
      <label class="field"><span>Which official entry is right? <span class="muted">(search by product or HSN)</span></span><div id="fbPick"></div></label>
      <label class="field"><span>Comment <span class="muted">(optional)</span></span><textarea class="input" id="fbNote" rows="3" maxlength="500" placeholder="e.g. this is sold pre-packaged and labelled"></textarea></label>
      <p class="small muted">Reports with the right entry become training rows in the model's own format: the answer comes from the official table, never from the comment.</p>`,
    footer: `<button class="btn" data-cancel>Cancel</button><button class="btn primary" id="fbSend">${icon('send')}Send report</button>`,
    onMount: el => {
      entryPicker($('#fbPick', el), {initial: d.search_query || d.question, onPick: e => { pick = e; }});
      $('[data-cancel]', el).onclick = closeLayer;
    }});
  $('#fbSend', dr).onclick = async () => {
    await api('/api/feedback', {method: 'POST', body: {question: d.question, answer: d.answer, status: d.status, shown_entry_id: shown?.entry_id,
      verdict: 'wrong', correct_entry_id: pick?.entry_id || null, comment: $('#fbNote', dr).value.trim() || null}});
    closeLayer(); m.fb = 'wrong'; persist(); drawThread(ctx);
    toast(pick ? 'Reported with the right entry. It will be used to retrain Saathi.' : 'Reported. Thank you.');
  };
}

function shownRate(d) {
  if (d.status === 'mismatch' || d.status === 'table_only') return (d.suggested_entry || d.verified_entry)?.gst_rate;
  return d.model_rate;
}
function shareText(d) {
  const e = d.verified_entry || d.suggested_entry;
  return `${d.question}\nGST: ${rateLabel(shownRate(d))}` + (e ? ` (HSN ${e.hsn}, Notification ${e.source})` : '') + '\nvia GST Saathi';
}

function answerCard(d, i, fb) {
  const e = d.verified_entry || d.suggested_entry;
  const rate = shownRate(d);
  const badge = {
    verified: `<span class="badge ok">${icon('shield')}Verified · Notification ${esc(d.verified_entry?.source)}</span>`,
    mismatch: `<span class="badge bad">${icon('alert')}Corrected by the official table</span>`,
    unverified: `<span class="badge warn">${icon('info')}Couldn't verify, check the entries below</span>`,
    table_only: `<span class="badge brand">${icon('book')}From the official table</span>`,
  }[d.status] || '';
  const split = e && Number(rate) === Number(e.gst_rate)
    ? (Number(rate) === 0 ? '<span>Exempt from GST</span>' : `<span>Within state <b>CGST ${rateLabel(e.cgst_rate)} + SGST ${rateLabel(e.sgst_rate)}</b></span><span>Other state <b>IGST ${rateLabel(e.igst_rate)}</b></span><span>HSN <b>${esc(e.hsn || '—')}</b></span>`) : '';
  const matches = (d.matches || []).slice(0, 4);
  return `<div class="answer"><div class="head"><span class="big">${rateLabel(rate)}</span>${badge}</div>
    ${split ? `<div class="split">${split}</div>` : ''}
    ${d.status === 'mismatch' ? `<div class="note">The model said ${rateLabel(d.model_rate)}, but the matching official entry “${esc(e.description.slice(0, 120))}” (HSN ${esc(e.hsn)}) is ${rateLabel(e.gst_rate)}. Showing the official rate.</div>` : ''}
    ${d.localized ? `<div class="loc" lang="${esc(d.localized.lang)}" dir="${d.localized.lang === 'ur' ? 'rtl' : 'auto'}"><b>${esc(d.localized.rate_line)}</b><div class="small muted">${esc(d.localized.note)}</div></div>` : ''}
    ${d.answer ? `<pre>${esc(d.answer)}</pre>` : (e ? `<pre>${esc(e.description)}\n${esc(e.schedule_label)}, S. No. ${esc(e.sno)}, Notification ${esc(e.source)}, in force from ${esc(e.effective_label)}</pre>` : '')}
    ${matches.length ? `<details style="margin:0 16px 12px"><summary class="small muted" style="cursor:pointer">Official entries checked (${matches.length})</summary><table class="t" style="margin-top:6px"><tbody>${matches.map(m => `<tr><td>${rateTag(m.gst_rate)}</td><td><span class="clamp">${esc(m.description)}</span><div class="sub">HSN ${esc(m.hsn || '—')} · ${esc(m.schedule_label)} S. No. ${esc(m.sno)} · ${esc(m.source)}</div></td></tr>`).join('')}</tbody></table></details>` : ''}
    <div class="acts">${e ? `<button class="btn sm primary" data-add="${i}">${icon('plus')}Add to catalog</button>` : ''}<button class="btn sm" data-calc="${rate ?? 0}">${icon('calc')}Calculate</button><button class="btn sm" data-copy="${i}">${icon('copy')}Copy</button><a class="btn sm" target="_blank" rel="noopener" href="${waLink(shareText(d))}">${icon('share')}WhatsApp</a>
      <span class="fb">${fb === 'correct' ? `<span class="small muted">${icon('check')} Marked right</span>` : fb === 'wrong' ? `<span class="small muted">${icon('alert')} Reported</span>`
        : `<button class="btn sm ghost" data-right="${i}" title="This answer is right">${icon('check')}Right</button><button class="btn sm ghost" data-wrong="${i}" title="Report a wrong answer">${icon('alert')}Wrong?</button>`}</span></div>
    ${d.seconds ? `<div class="foot" style="padding-top:8px">${d.search_query ? `Searched the official table for “${esc(d.search_query)}”. ` : ''}Answered in ${d.seconds}s, then checked against the official table.</div>` : ''}</div>`;
}

async function loadHistory() {
  const seen = new Set();  // newest first; a question asked again is listed once
  const rows = (await api('/api/activity?limit=40').catch(() => [])).filter(a => {
    const k = (a.question || '').trim().toLowerCase();
    return !seen.has(k) && seen.add(k);
  }).slice(0, 20);
  const h = $('#hist');
  if (!h) return;
  h.innerHTML = rows.length ? rows.map(a => `<a href="#/ask?q=${encodeURIComponent(a.question)}"><div>${esc(a.question)}</div><div class="small muted">${a.rate_label ? rateLabel(a.rate) + ' · ' : ''}${esc((a.status || '').replace('_', ' '))} · ${fmtDate(a.created_at.slice(0, 10))}</div></a>`).join('')
    : '<p class="muted" style="padding:14px">Your questions will appear here.</p>';
}
