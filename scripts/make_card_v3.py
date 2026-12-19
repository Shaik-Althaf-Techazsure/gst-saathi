"""Write the v3 model card (README.md) and dataset card from the eval results and run state.

  .venv/bin/python -I scripts/make_card_v3.py OUT_DIR
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag import REWRITE_V3, SYSTEM_V3  # noqa: E402

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
EV = ROOT / "eval/v3"
state = json.loads((ROOT / "data/state.json").read_text())
runs = {v: json.loads((ROOT / f"data/run_result_{v}.json").read_text()) for v in ("v1", "v2", "v3")}
_env = __import__("os").environ
REL = _env.get("REL", "v3")            # training version of the released adapter: v3, v31 or v4
RT = _env.get("RT", "v31_8bit" if REL == "v31" else "v3_8bit")   # its eval tag (as the app runs it)
BT = _env.get("BT", "base_v3pipe_8bit")                           # base model, same pipeline and search
VN = {"v31": "v3.1", "v4": "v4", "v5": "v5", "v6": "v6", "v7": "v7"}.get(REL, "v3")
PRV = _env.get("PRV")                  # previous release's eval tag, shown next to the new one (v3f_8bit, v5_8bit)
PVN = "v5" if (PRV or "").startswith("v5") else "v3"   # its name
for v in ("v31", "v4", "v5", "v6", "v7"):
    if (ROOT / f"data/run_result_{v}.json").exists():
        runs[v] = json.loads((ROOT / f"data/run_result_{v}.json").read_text())
run4 = json.loads((ROOT / "data/run_result_v3_4b.json").read_text()) if (ROOT / "data/run_result_v3_4b.json").exists() else None
table = pd.read_csv(ROOT / "data/processed/rate_table.csv", dtype=str)
train = pd.read_csv(ROOT / f"data/processed/final_train_{REL}.csv")
train3 = pd.read_csv(ROOT / "data/processed/final_train_v3.csv")
test = pd.read_csv(ROOT / "data/processed/test.csv", dtype={"hsn": str})
changed = dict(zip(test.entry_id, test.changed))
HF_USER = "TechAZsure"
MODEL_REPO = f"{HF_USER}/gst-saathi-qwen3.5-2b"
DATA_REPO = f"{HF_USER}/gst-rates-india-2026"
GITHUB = "https://github.com/Shaik-Althaf-Techazsure/gst-saathi"
NAMES = {"hi": "Hindi", "bn": "Bengali", "mr": "Marathi", "te": "Telugu", "ta": "Tamil", "gu": "Gujarati",
         "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi", "or": "Odia", "as": "Assamese", "ur": "Urdu",
         "en": "English/Hinglish"}


def load(tag):
    p = EV / f"{tag}.jsonl"
    return pd.read_json(p, lines=True) if p.exists() else None


def sc(df, native):
    if df is None:
        return None
    d = df[df.lang != "en"] if native else df[df.lang == "en"]
    if not len(d):
        return None
    hs = d.hsn_ok.dropna().astype(bool)
    ch = d[d.entry_id.map(changed).fillna(False).astype(bool)]
    return dict(n=len(d), rate=d.rate_ok.mean(), hsn=hs.mean() if len(hs) else None,
                changed=ch.rate_ok.mean() if len(ch) else None,
                found=d.retrieved.mean() if "retrieved" in d else None,
                script=d.script_ok.dropna().astype(bool).mean() if "script_ok" in d and d.script_ok.notna().any() else None)


def p(x):
    return "–" if x is None else f"{100 * x:.1f}%"


R = {t: load(t) for t in dict.fromkeys(("frontier_gemma-4-31b-it", "frontier_qwen3.5-397b", "app_v2_8bit",
                                         "base_v3pipe_8bit", BT, "v3_8bit", "v3f_8bit", "v31_8bit", "v4_8bit", PRV, RT, "v3_4b_4bit"))
     if t}
NATIVE = [("Gemma 4 31B (hosted by Adaption), alone", "frontier_gemma-4-31b-it"),
          ("Qwen 3.5 397B (hosted by Adaption), alone", "frontier_qwen3.5-397b"),
          ("App before v3: GST Saathi v2 + search on the question as typed", "app_v2_8bit"),
          ("Qwen3.5-2B (base) + v3 pipeline (its own rewrite, search, answer)", BT)]
if RT != "v3_8bit" and not PRV:
    NATIVE.append(("GST Saathi v3, exact-word search (first v3 release)", "v3_8bit"))
if PRV:
    NATIVE.append((f"GST Saathi {PVN} + v3 pipeline (previous release)", PRV))
NATIVE.append((f"**GST Saathi {VN} + v3 pipeline{', spelling-tolerant search' if RT != 'v3_8bit' else ''} (the app)**", RT))
nat = {t: sc(R[t], True) for _, t in NATIVE}
rows_nat = "\n".join(f"| {n} | {p(nat[t]['rate'])} | {p(nat[t]['hsn'])} | {p(nat[t]['found'])} | "
                     f"{'– (fixed English format)' if t.startswith('frontier') else p(nat[t]['script'])} |"
                     for n, t in NATIVE if nat[t])
v3, v2app, base3 = nat[RT], nat["app_v2_8bit"], nat[BT]

langs = sorted({x for x in R[RT].lang.unique() if x != "en"}, key=lambda k: NAMES[k])
COLS = ["app_v2_8bit", PRV or "v3_8bit"] + ([RT] if RT != "v3_8bit" else [])
per_lang = "\n".join(f"| {NAMES[k]} | " + " | ".join(p(R[c][R[c].lang == k].rate_ok.mean()) for c in COLS) + " |" for k in langs)
per_lang_head = (f"| Language | App before v3 | GST Saathi {PVN} (previous release) |" if PRV else
                 "| Language | App before v3 | GST Saathi v3 (first release) |") if RT != "v3_8bit" else "| Language | App before v3 | GST Saathi v3 |"
per_lang_head += f" GST Saathi {VN} (the app) |" if RT != "v3_8bit" else ""
per_lang_head += "\n|---|---|---|" + ("---|" if RT != "v3_8bit" else "")

# English: the v2 release's four setups (eval/*.jsonl) + v3 + frontier
def v2score(tag):
    pr = pd.read_json(ROOT / f"eval/{tag}_predictions.jsonl", lines=True).merge(test[["prompt", "hsn"]], on="prompt", how="left")
    has = pr.hsn.notna() & (pr.hsn.astype(str).str.strip() != "")
    return dict(rate=pr.correct.mean(), changed=pr[pr.changed].correct.mean(), hsn=pr[has].hsn_ok.mean())


EN = [("Gemma 4 31B (hosted by Adaption), alone", sc(R["frontier_gemma-4-31b-it"], False)),
      ("Qwen 3.5 397B (hosted by Adaption), alone", sc(R["frontier_qwen3.5-397b"], False)),
      ("Qwen3.5-2B (base), alone", v2score("base_2b_8bit")),
      ("GST Saathi v2, alone", v2score("tuned_v2_8bit")),
      ("Qwen3.5-2B (base) + 5 official entries", v2score("base_2b_rag_8bit")),
      ("GST Saathi v2 + 5 official entries", v2score("tuned_v2_rag_8bit")),
      *([(f"GST Saathi {PVN} + 5 official entries (previous release)", sc(R[PRV], False))] if PRV else []),
      (f"**GST Saathi {VN} + 5 official entries (the app)**", sc(R[RT], False))]
rows_en = "\n".join(f"| {n} | {p(s['rate'])} | {p(s['changed'])} | {p(s['hsn'])} |" for n, s in EN if s)
v2rag = v2score("tuned_v2_rag_8bit")
_d = round((v2rag["rate"] - v3en_tmp["rate"]) * len(test)) if (v3en_tmp := sc(R[RT], False)) else 0
EN_DIFF = ("the same as" if _d == 0 else f"{_d} question{'s' if _d != 1 else ''} fewer than" if _d > 0
           else f"{-_d} question{'s' if _d != -1 else ''} more than")
fq = sc(R["frontier_qwen3.5-397b"], False) or {}
fg = sc(R["frontier_gemma-4-31b-it"], False) or {}
v3en = sc(R[RT], False) or {}
prev = nat[PRV] if PRV else v3
v3en_prev = (sc(R[PRV], False) if PRV else None) or v3en
WHY_PREV = {"v5": "The extra training questions in\n  the 12 languages, translated with Adaption, mostly improve the English search query the model writes.",
            "v6": "v6 adds WhatsApp-style training\n  questions written by Adaptive Data; its larger gain is on WhatsApp-style questions (below).",
            "v7": "v7 adds training questions about\n  bill lines, item names written the way suppliers print them; on this set it fixes 10 of v5's answers and breaks 16,\n  and it is ahead on the other three sets and on the bills (below)."}.get(REL, "")
V5_BULLET = (f"""- **{VN} vs {PVN}, the previous release: {p(prev['rate'])} → {p(v3['rate'])} correct rates, HSN heading
  {p(prev['hsn'])} → {p(v3['hsn'])}, right entry found {p(prev['found'])} → {p(v3['found'])}.** {WHY_PREV}
""" if PRV else "")
# the v3.1 and v4 experiments were measured against v3 (v3f_8bit, spelling-tolerant search)
hist = sc(R["v3f_8bit"], True) if R.get("v3f_8bit") is not None else (prev if PRV else None)
hist_en = sc(R["v3f_8bit"], False) if R.get("v3f_8bit") is not None else None

tasks = train.task.value_counts().to_dict()
tl = train.lang.value_counts().to_dict()
lang_txt = ", ".join(f"{NAMES.get(k, k)} {v:,}" for k, v in tl.items())
vis = ROOT / "docs/visualize"
has_vis = vis.exists() and any(vis.iterdir())
n_test_native = int(pd.read_csv(ROOT / "data/adaption/test_native.csv").query("target_language_code != 'original'").shape[0])

by_script = R[RT][R[RT].lang != "en"].groupby("lang").script_ok.mean()
weak = [NAMES[k] for k, v in by_script.items() if v < 0.5]
script_note = (f"- {VN}: answers come in the user's script for {', '.join(NAMES[k] for k, v in by_script.items() if v >= 0.5)}; "
               f"for {', '.join(weak)} they come in English, because those languages' training answers were in English."
               if weak else "")

v31 = sc(R["v31_8bit"], True) if R.get("v31_8bit") is not None else None
v31en = sc(R["v31_8bit"], False) if R.get("v31_8bit") is not None else None
V31_TRIED = (f"""

Tried and not released: **v3.1** generated every native-script answer from the table with per-language templates
(rate line and note in the user's script). Answers in the user's script rose from {p((hist or v3)['script'])} to {p(v31['script'])}, but
correct rates fell to {p(v31['rate'])} (English {p(v31en['rate'])}), so v3 {"stayed" if PRV else "stays"} the released model (predictions in `eval/v3/v31_8bit.jsonl`).
AutoScientist run `{state.get('run_v31_id')}`.""" if REL in ("v3", "v5", "v6", "v7") and v31 else "")
SEARCH_NOTE = ("""
The app's search also tolerates spelling variants of Indian product names (agarwati / agarbatti, nadavaram /
nadaswaram, shankarjang / sankarjang): a word the table does not contain is matched to the closest table words
after normalising common transliteration differences. And whatever language the model answers in, the app shows
the verified rate in the user's own language (12 languages; the numbers come from the official entry, never from
the model).
""" if RT != "v3_8bit" else "")
SHOTS = ("""![A Tamil question about retreaded tractor tyres: verified 5% from Notification 02/2026, with the rate line in Tamil](screenshots/ask_tamil.png)

""" + ("""| Check a supplier's bill from a photo | Invoice audit after a rate change |
|---|---|
| ![A supplier bill read from a photo, each line checked against the rate in force](screenshots/bills.png) | ![Invoice audit](screenshots/invoices_6.png) |

""" if (ROOT / "docs/screenshots/bills.png").exists() else """| Invoice audit after a rate change | Compliance dashboard |
|---|---|
| ![Invoice audit](screenshots/invoices_6.png) | ![Dashboard](screenshots/dashboard.png) |

""") if (ROOT / "docs/screenshots/ask_tamil.png").exists() else "")
NEW_V7 = ("""**New in v7:** a **Check a bill** page (photo → every line checked against the rate in force on the bill's date →
credit-note request), with a new 120-bill benchmark, and training questions about bill lines whose item names
Adaptive Data wrote the way suppliers print them. On those names v7 finds the rate in force on 94.0% of lines
(v5: 87.6%); details and the release rule under *Results*.

""" if REL == "v7" else "")
APP = """### What the app does with it

The model runs inside a GST workspace for small traders ([code](""" + GITHUB + """)), on a 4 GB laptop GPU:

- **Ask Saathi** in 13 languages, typed or spoken. Every rate is checked against the official entry before it
  is shown. A **Wrong?** button lets the user pick the right entry; each report becomes training rows in this
  model's format, ready to send back to Adaptive Data and AutoScientist (`scripts/feedback_to_adaption.py`).
- **Check a bill** from a photo: the same model reads the supplier's bill, every line is checked against the
  rate in force on the bill's date, and the credit-note request is drafted (results below).
- **Item import** from Tally or Excel: each product is matched to its entry and flagged when it carries a rate
  that is no longer in force.
- **Invoices** taxed at the rate in force on the invoice date, with an audit that catches over- and
  under-charging after a rate change.
- **GSTR-1** for a month, built from the invoices: B2B, B2CL, B2CS, the HSN summary split B2B/B2C, and the
  documents table, as GST-portal JSON and CSV, with warnings for invoices that need a credit or debit note.
- Runs as one Docker container: optional password sign-in, one-click SQLite backup, installable on a phone,
  security headers, tests in CI.

"""
V4_NOTE = ("""   **v4:** 1,000 more training questions (for the entries v2 had not translated first) were translated into all
   12 languages with Adaption's translate: 11,999 new questions in Indian scripts. Each became a `rewrite` row, and
   100 per language also a `grounded` row; Adaption's translated answer was kept when its rate, HSN and notification
   numbers still matched the table (65%), otherwise the table's answer was used. To keep training time the same,
   2,000 of v3's English answer rows were kept (English answering was already at 99%).
""" if REL == "v4" else "")
v4n = sc(R["v4_8bit"], True) if R.get("v4_8bit") is not None else None
v4e = sc(R["v4_8bit"], False) if R.get("v4_8bit") is not None else None
V4_TRIED = (f"""

Tried and not released: **v4** added 11,999 more training questions in the 12 languages, translated with
Adaption's translate (120 credits), and cut v3's English answer rows from 5,084 to 2,000 to keep training time.
On the 12-language test it found the right entry {p(v4n['found'])} of the time (v3: {p((hist or prev)['found'])}), got {p(v4n['rate'])} of
rates (v3: {p((hist or prev)['rate'])}) and {p(v4n['hsn'])} of HSN headings (v3: {p((hist or prev)['hsn'])}); on English it fell to {p(v4e['rate'])}
(v3: {p((hist_en or v3en_prev)['rate'])}). Over all 511 questions the two tied, so v3 stayed released{"; v5 then kept every English row" if REL in ("v5", "v6", "v7") else "; the next run keeps every English row"}.
Predictions in `eval/v3/v4_8bit.jsonl`, AutoScientist run `{state.get('run_v4_id')}`.""" if REL in ("v3", "v5", "v6", "v7") and v4n else "")
_v6m = load("v6_messy_8bit") if REL == "v6" else None


def _v6_tried():
    """v6 against v5 on every held-out set, from the prediction files."""
    pairs = [("v5_8bit", "v6_8bit"), ("v5_messy_8bit", "v6_messy_8bit"), ("v5_messynat_8bit", "v6_messynat_8bit")]
    if REL not in ("v5", "v7") or not all((EV / f"{t}.jsonl").exists() for pr in pairs for t in pr):
        return ""
    from math import comb
    fix = brk = 0
    rates = {}
    for a, b in pairs:
        m = load(a).merge(load(b), on=["q", "lang"], suffixes=("_5", "_6"))
        fix += int((~m.rate_ok_5 & m.rate_ok_6).sum()); brk += int((m.rate_ok_5 & ~m.rate_ok_6).sum())
        for part, sub in ((("native", m[m.lang != "en"]), ("english", m[m.lang == "en"])) if a == "v5_8bit" else ((a, m),)):
            rates[part] = (sub.rate_ok_5.mean(), sub.rate_ok_6.mean(), len(sub))
    n, k = fix + brk, min(fix, brk)
    pv = 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    R6 = lambda key: f"{p(rates[key][1])} (v5 {p(rates[key][0])})"
    total = sum(v[2] for v in rates.values())
    return f"""

Tried and not released: **v6** added {len(pd.read_csv(ROOT / "data/processed/final_train_v6.csv")) - len(train):,} WhatsApp-style training rows: Adaptive Data rewrote 2,000
English training questions (goods outside the test set) with the same Blueprint as the WhatsApp-style test, and each
rewrite was answered from its official entry (AutoScientist run `{state.get('run_v6_id')}`, win rate
{p(runs['v6']['best_win_rate'])}). On the held-out sets it got 12 Indian scripts {R6('native')}, English
{R6('english')}, WhatsApp-style in Hinglish {R6('v5_messy_8bit')} and WhatsApp-style in Indian scripts
{R6('v5_messynat_8bit')}. Over all {total} questions v6 fixes {fix} of v5's answers and breaks {brk} (sign test
p = {pv:.2f}): no clear difference, and weaker on the Indian-script WhatsApp-style questions, so v5 {"stays" if REL == "v5" else "stayed"} released.
Predictions in `eval/v3/v6_*.jsonl`, data in `train_v6.csv`."""


V6_TRIED = _v6_tried()


def _full_note():
    """Every test question on Kaggle's T4 (full-benchmark notebook): v7 against v5, when both runs are saved."""
    def tot(d):
        try:
            a, m, n = (json.loads((ROOT / d / f"kaggle_adapted{x}_summary.json").read_text()) for x in ("", "_messy", "_messynat"))
        except FileNotFoundError:
            return None
        parts = [a["native"], a["english"], m["messy"], n["native"]]
        return sum(x["rate"] * x["n"] / 100 for x in parts), sum(x["n"] for x in parts)
    t7, t5 = tot("eval/kaggle_full_v7"), tot("eval/kaggle_full")
    if not (t7 and t5):
        return ""
    return (f" On every test question ({t7[1]:,}, the full-benchmark Kaggle notebook) v7 is right on {round(t7[0]):,} "
            f"({100 * t7[0] / t7[1]:.1f}%) and v5 on {round(t5[0]):,} ({100 * t5[0] / t5[1]:.1f}%): on text the two are within a point.")


def _v7_why():
    """The release rule, stated before v7's results, and how v7 met it against v5."""
    if REL != "v7":
        return ""
    from math import comb
    fix = brk = total = 0
    for sfx in ("_8bit", "_messy_8bit", "_messynat_8bit"):
        m = load("v5" + sfx).merge(load("v7" + sfx), on=["q", "lang"], suffixes=("_5", "_7"))
        fix += int((~m.rate_ok_5 & m.rate_ok_7).sum()); brk += int((m.rate_ok_5 & ~m.rate_ok_7).sum()); total += len(m)
    n, k = fix + brk, min(fix, brk)
    pv = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
    b = {}
    for t in ("v5", "v7"):
        law = ff = nl = 0
        for sfx in ("", "_printed"):
            rows = [json.loads(x) for x in (ROOT / f"eval/bills/{t}{sfx}/lines.jsonl").read_text().splitlines() if x.strip()]
            nl += len(rows); law += sum(r["law_ok"] for r in rows)
            ff += sum(r["verdict"] in ("over", "under") and r["gold_verdict"] == "ok" for r in rows)
        b[t] = (law, ff, nl)
    return f"""

**Why v7 replaced v5.** The rule was written down before v7's results: v7 is released only if, over all {total}
held-out text questions, it fixes at least as many of v5's answers as it breaks, and on the 120 test bills it finds
the rate in force more often without more false flags. Text: v7 fixes {fix} and breaks {brk} (sign test p = {pv:.2f}, so
on text the two are level). Bills: the rate in force on {b['v7'][0]} of {b['v7'][2]} lines against {b['v5'][0]}, with {b['v7'][1]} false
flags against {b['v5'][1]}. The gain is on item names as suppliers print them (below). AutoScientist run
`{state.get('run_v7_id')}`, win rate {p(runs['v7']['best_win_rate'])}.{_full_note()}"""


V7_WHY = _v7_why()
V6_MESSY = (f"""

v6 was trained on WhatsApp-style questions that Adaptive Data wrote for other goods (none of the test entries).
When the right entry is among the five found, v6 gets the rate wrong on {int((_v6m.retrieved & ~_v6m.rate_ok).sum())} of
{int(_v6m.retrieved.sum())} questions.""" if _v6m is not None else "")
MT = _env.get("MT", RT.replace("_8bit", "_messy_8bit"))   # released adapter on the WhatsApp-style set
_m = {k: sc(load(t), True) for k, t in (("saathi", MT), ("base", "base_messy_8bit"),
                                       ("gemma", "frontier_gemma-4-31b-it_messy"), ("qwen", "frontier_qwen3.5-397b_messy"))}
_mp = sc(load(PRV.replace("_8bit", "_messy_8bit")), True) if PRV and PVN == "v5" else None   # previous release
_mp_row = f"| GST Saathi {PVN} (previous release) | {p(_mp['rate'])} | {p(_mp['hsn'])} | {p(_mp['found'])} |\n" if _mp else ""
_nm = len(pd.read_csv(ROOT / "data/processed/test_messy.csv")) if (ROOT / "data/processed/test_messy.csv").exists() else 0
MESSY = (f"""
## Results: {_nm} WhatsApp-style questions written with Adaptive Data

Real questions arrive as WhatsApp messages, not textbook English. Adaption's Adaptive Data rewrote the
{len(test)} held-out English questions under a Blueprint describing how Indian shopkeepers type: romanized Hinglish,
typos, shorthand, no punctuation ("bhai wood pulp jo mechanical n chemical mix karke banta h uspe gst kitna lagega? bill me kya rate dalu pls batao"). {_nm} rewrites
kept the product and became a third test set; the correct answer still comes from the official table
(`test_messy.csv` in the dataset).

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), alone | {p(_m['gemma']['rate'])} | {p(_m['gemma']['hsn'])} | – |
| Qwen 3.5 397B (hosted by Adaption), alone | {p(_m['qwen']['rate'])} | {p(_m['qwen']['hsn'])} | – |
| Qwen3.5-2B base, same pipeline | {p(_m['base']['rate'])} | {p(_m['base']['hsn'])} | {p(_m['base']['found'])} |
{_mp_row}| **GST Saathi {VN}** | **{p(_m['saathi']['rate'])}** | **{p(_m['saathi']['hsn'])}** | {p(_m['saathi']['found'])} |

The spelling-tolerant search finds the right entry for nearly all of them, so the base model reading the same
entries gets the rate too; adaptation adds the HSN code ({p(_m['base']['hsn'])} → {p(_m['saathi']['hsn'])}). The large models,
answering from memory, stay below half.{V6_MESSY}
""" if all(_m.values()) else "")
MNT = _env.get("MNT", RT.replace("_8bit", "_messynat_8bit"))   # released adapter, WhatsApp-style in Indian scripts
_mn = {k: sc(load(t), True) for k, t in (("saathi", MNT), ("base", "base_messynat_8bit"),
                                        ("gemma", "frontier_gemma-4-31b-it_messynat"), ("qwen", "frontier_qwen3.5-397b_messynat"))}
_mnp = sc(load(PRV.replace("_8bit", "_messynat_8bit")), True) if PRV and PVN == "v5" else None
_mnp_row = f"| GST Saathi {PVN} (previous release) | {p(_mnp['rate'])} | {p(_mnp['hsn'])} | {p(_mnp['found'])} |\n" if _mnp else ""
_mnf = ROOT / "data/processed/test_messy_native.csv"
_mnl = pd.read_csv(_mnf).lang.value_counts() if _mnf.exists() else None
MESSY_NAT = (f"""
### WhatsApp-style in Indian scripts: {int(_mnl.sum())} questions

The same Blueprint, written for the 12 languages ("keep the language and the script, write it like a real
message"), rewrote the 300 Indian-script questions scored above. A rewrite was dropped when it was no longer in an
Indian script, or when it added any number the original did not have or kept only some of its rate options
(Adaptive Data sometimes answered the question instead of rewriting it). {int(_mnl.sum())} remain, {_mnl.min()}–{_mnl.max()} per language
(`test_messy_native.csv` in the dataset).

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), alone | {p(_mn['gemma']['rate'])} | {p(_mn['gemma']['hsn'])} | – |
| Qwen 3.5 397B (hosted by Adaption), alone | {p(_mn['qwen']['rate'])} | {p(_mn['qwen']['hsn'])} | – |
| Qwen3.5-2B base, same pipeline | {p(_mn['base']['rate'])} | {p(_mn['base']['hsn'])} | {p(_mn['base']['found'])} |
{_mnp_row}| **GST Saathi {VN}** | **{p(_mn['saathi']['rate'])}** | **{p(_mn['saathi']['hsn'])}** | {p(_mn['saathi']['found'])} |
""" if all(_mn.values()) and _mnl is not None else "")
LINKS = """
**Try and check it:** [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi) (every benchmark answer
next to the base model and two large models, plus the official table, in your browser) ·
[try it on a free Kaggle GPU: ask, and check a bill](https://www.kaggle.com/code/techazsure/gst-saathi-try-it-ask-and-check-a-bill) ·
[rerun the benchmark on Kaggle GPUs](https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark) ·
[app and code](""" + GITHUB + """) · [dataset](https://huggingface.co/datasets/""" + DATA_REPO + """)
"""
_qf = ROOT / "data/adaption_quality.json"
_q = json.loads(_qf.read_text()) if _qf.exists() else {}
_qrows = [(label, _q[k]) for label, k in (("Seed questions → Adaptive Data (v1/v2 training)", "seed_id"),
                                          ("English test questions → WhatsApp-style test set", "messy_id"),
                                          ("English training questions → WhatsApp-style training rows (v6)", "messy_train_id"),
                                          ("Indian-script test questions → WhatsApp-style in the same script", "messy_native_id"),
                                          ("Official descriptions → item names as suppliers print them (bill test set)", "bill_names_id"),
                                          ("Official descriptions → supplier item names (v7 training, 879 entries)", "bill_names_train_id"))
          if k in _q]
QUALITY = ("""
### Adaption's own grade of the data it adapted

Adaption grades its Adaptive Data jobs on a sample of 100 rows, before and after (out of 10):

| Job | Grade before → after | Score before → after |
|---|---|---|
""" + "\n".join(f"| {label} | {q['grade_before']} → {q['grade_after']} | {q['score_before']:.1f} → {q['score_after']:.1f} |" for label, q in _qrows) + """

The score rates the rows as a whole, the rewritten answers included. GST Saathi keeps only the rewritten
questions and regenerates each answer from the official entry, because a rate has to come from the notification.
""" if _qrows else "")
def _bill(tag):
    f = ROOT / "eval/bills" / tag / "summary.json"
    return json.loads(f.read_text()) if f.exists() else None


_BS = REL if REL in ("v5", "v7") else "v5"   # the released adapter's bill runs
_B = {t: _bill(t) for t in ("v5", "v7", "base", "table", "v5_oracle", "v7_oracle", "base_oracle", "table_oracle",
                            "v5_printed", "v7_printed", "base_printed", "table_printed")}
_bp = lambda x: "–" if x is None else f"{x:.1f}%"  # noqa: E731


def _inr(x):
    s = f"{x:,.0f}".replace(",", "")
    head, tail = s[:-3], s[-3:]
    return "₹" + (",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]) + "," if head else "") + tail


def _flags(tag):
    """(right when a verdict is given %, flags that are real, flags) from eval/bills/TAG/lines.jsonl."""
    f = ROOT / "eval/bills" / tag / "lines.jsonl"
    if not f.exists():
        return None, 0, 0
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    given = [x for x in rows if x["verdict"] not in ("unknown", "missed")]
    fl = [x for x in rows if x["verdict"] in ("over", "under")]
    return (100 * sum(x["verdict"] == x["gold_verdict"] for x in given) / len(given) if given else None,
            sum(x["gold_verdict"] != "ok" for x in fl), len(fl))


def _brow(label, b, tag):
    if not b:
        return ""
    v = b["verdicts"]
    rg, real, nf = _flags(tag)
    return (f"| {label} | {_bp(b['lookup']['law_rate_right'])} | {_bp(v['line_verdict_right'])} | {_bp(rg)} | "
            f"{_bp(v['wrong_rates_caught'])} | {real} of {nf} | {_bp(v['unknown'])} |\n")


_rows = "".join(_brow(f"{set_}: {who}", _B[t], t) for set_, sfx in (("Official names", ""), ("Supplier-printed names", "_printed"),
                                                                    ("Official names, lines typed in", "_oracle"))
                for who, t in ((f"**GST Saathi {VN}**", _BS + sfx),) + ((("GST Saathi v5 (previous release)", "v5" + sfx),) if _BS != "v5" else ())
                + (("base Qwen3.5-2B, same pipeline", "base" + sfx), ("keyword search, no model", "table" + sfx)))
_orc = [(who, _B[t]) for who, t in (("GST Saathi", _BS + "_oracle"), ("the base model", "base_oracle"), ("keyword search", "table_oracle")) if _B[t]]
_v5, _v5p = _B[_BS], _B[_BS + "_printed"]


def _excess(tag):
    """(excess found on lines really overcharged, capped; real excess; excess claimed on lines wrongly flagged)."""
    f = ROOT / "eval/bills" / tag / "lines.jsonl"
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
    ov = lambda r: max(r["difference"] or 0, 0)  # noqa: E731
    return (sum(min(ov(r), r["gold_over"]) for r in rows if r["verdict"] == "over" and r["gold_verdict"] == "over"),
            sum(r["gold_over"] for r in rows if r["gold_verdict"] == "over"),
            sum(ov(r) for r in rows if r["verdict"] == "over" and r["gold_verdict"] != "over"))


_xs = [a + b for a, b in zip(_excess(_BS), _excess(_BS + "_printed"))]


def _frac(key):
    """'a/b' summed over both bill sets of the released adapter."""
    parts = [tuple(map(int, b["gstin"][key].split("/"))) for b in (_v5, _v5p) if b]
    return f"{sum(x for x, _ in parts)}/{sum(y for _, y in parts)}"
BILLS = ("""
## Results: checking supplier bills from a photo

The app's **Check a bill** page takes a photo of a supplier's bill. The same Qwen3.5-2B reads it with its own vision
encoder (the adapter is switched off for reading: it was trained on text, and with it on the model stops following
the reading format), the person corrects anything misread, and every line goes through this adapter's pipeline and is
compared with the rate in force **on the bill's date**. Wrong rates come back with the rupees over- or undercharged
and a credit-note request for the supplier; a seller GSTIN that fails its check digit is flagged.

Benchmark (new, in the dataset): {nb} synthetic bills made by `scripts/make_bills.py`, {nl} lines, every item a
held-out test entry; {nw} lines charged a wrong rate (the abolished 12% or 28% slab, the rate before a 2026 change,
or another slab); three layouts (printed A4 invoice, thermal receipt, billing-app table), rotated, blurred and
JPEG-compressed like phone photos; fictional sellers. In the second set the items carry the names suppliers print
("CONDENSED MILK 400G TIN", "SS WIRE 1MM 5KG COIL"), written by **Adaptive Data** from the official descriptions
(`scripts/bill_names.py`) and read by hand against them (4 of 138 dropped: the product had changed).
Each line is asked about without its pack size and in normal case; when this adapter's answer matches no official
entry, the same model picks one of the three closest entries or none, and the app marks that line for a second look.
These steps were chosen on bills and Adaptive Data item names made from entries **outside** the test set (149
supplier-style names, measured with v5: rates in force right 33 as printed, 78 cleaned up, 136 with the pick; see
`eval/README.md`).
All systems below check the same readings; a line counts as found when the reading has it.

| 60 bills each, 4 GB laptop GPU | Rate in force found | Line verdict right | Right when it gives one | Wrong rates caught | Flags that are real | Not sure |
|---|---|---|---|---|---|---|
{rows}

{bullets}""".format(
    nb=sum(b["bills"] for b in (_v5, _v5p) if b), nl=sum(b["lines"] for b in (_v5, _v5p) if b),
    nw=sum(b["wrong_lines"] for b in (_v5, _v5p) if b), rows=_rows.rstrip("\n"),
    bullets="".join(x for x in (
        f"- Reading: {_bp(_v5['read']['rate_read'])} of the lines read carry the right GST %, {_bp(_v5['read']['hsn_read'])} the right HSN; "
        f"the seller GSTIN is read exactly on {_bp(_v5['read']['seller_gstin_exact'])} of bills, the date on {_bp(_v5['read']['date_exact'])}; "
        f"about {_v5['read']['seconds_per_bill']:.0f} s a bill.\n" if _v5 else "",

        f"- Seller GSTIN typos caught on both sets: {_frac('typos_caught')} (false flags {_frac('false_flags')}); "
        f"excess GST found on the overcharged lines of both sets {_inr(_xs[0])} of {_inr(_xs[1])} (claimed on lines wrongly "
        f"called overcharged: {_inr(_xs[2])}).\n" if _v5 else "",
        "- *Flags that are real*: of the lines a system calls over- or undercharged, how many are; each wrong flag would "
        "be a wrong complaint to the supplier. *Not sure*: no entry matched and the model picked none of the three "
        "closest; the app shows those entries with their rates for the person to choose.\n"
        "- Lines charged an abolished slab (12% or 28%) are wrong whatever the item, so every system catches most of them; "
        "the differences are in **false alarms** (a right rate flagged as wrong, which would send the supplier a wrong "
        "complaint) and in finding the **rate in force**, which sets the amount of the credit note.\n")))) if _v5 else ""
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from search_rank_report import section as _rank_section  # noqa: E402
_rk = _rank_section("###") if REL == "v7" else ""
RANK_UPDATE = _rk + "\n\n" if _rk else ""

SEARCH_TRIED = ("""
### Search changes tried and kept off

21 of v5's 31 wrong answers on the 511 test questions were search misses. Two fixes were measured first
(details in [`eval/search_probes.md`](""" + GITHUB + """/blob/main/eval/search_probes.md)):
multilingual-e5 embedding search (alone it finds the right entry for 46% of Indian-script questions; fused with
keyword search 86.7% against 86.0%, but lower on English and WhatsApp-style), and three English queries per
question by beam search (right entry 86.7% against 86.0%, right rate 90.0% against 90.7%). Neither paid for
itself, so the app keeps one query and keyword search.
""" if (ROOT / "eval/search_probes.md").exists() else "")
V5_NOTE = ("""   **v5:** v3's data plus the 11,999 more training questions in the 12 languages that Adaption's translate produced
   for v4 (1,000 more questions, each into all 12 languages). Each became a `rewrite` row, and 150 per language
   also a `grounded` row; Adaption's translated answer was kept when its rate, HSN and notification numbers still
   matched the table, otherwise the table's answer was used. Unlike v4, every one of v3's English rows was kept.
""" if REL in ("v5", "v6", "v7") else "")
_nb = len(pd.read_csv(ROOT / "data/processed/train_messy.csv")) if (ROOT / "data/processed/train_messy.csv").exists() else 0
V6_NOTE = (f"""   **v6:** v5's data plus WhatsApp-style questions. Adaptive Data rewrote 2,000 English training questions (goods
   outside the test set) the way shopkeepers type, with the same Blueprint as the WhatsApp-style test; {_nb:,} kept
   the product. Each became a `grounded` row (up to two phrasings per question) whose answer is generated from the
   official entry: {len(train) - (len(pd.read_csv(ROOT / "data/processed/final_train_v5.csv")) if REL == "v6" else 0):,} new rows.
""" if REL == "v6" else "")
_b7 = pd.read_csv(ROOT / "data/processed/final_train_v7.csv") if REL == "v7" else None
V7_NOTE = (f"""   **v7:** v5's data plus {len(_b7) - len(pd.read_csv(ROOT / "data/processed/final_train_v5.csv")):,} bill-line rows. Adaptive Data rewrote the official descriptions of 879
   entries outside the test set (and outside the 150 used to tune the bill check) the way suppliers print them on
   bills; 863 kept the product (`bill_item_names_train.csv`). Each name became the question the bill check asks
   (cleaned up, with the HSN; some also without the HSN or as printed) and a `grounded` row with the 8 entries the
   app's search finds, the right one always among them, answered from the official entry. About 8% leave the right
   entry out and teach the answer "none of the entries matches".
""" if REL == "v7" else "")
V31_NOTE = ("""   **v3.1:** every answer to a question in an Indian script is generated from the table, like the English
   ones: the rate split and the closing note in the question's script (one template per language, translated
   with Gemma 4 31B hosted by Adaption and checked to be entirely in that language's Unicode block), and the HSN
   code, official entry text and notification exactly as published. In v3, 7 of the 12 languages had English
   answers, and some Adaption-translated answers had a garbled source line; v3.1 fixes both.
""" if REL == "v31" else "")

LIMIT_ML = (""", and the
  WhatsApp-style Indian-script set on Adaptive Data's rewrites of those, about 22 per language: per-language
  numbers are rough""" if MESSY_NAT else """. The
  WhatsApp-style set is romanized Hinglish; messy typing in Indian scripts is not measured yet""")
card = f"""---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
library_name: peft
language: [en, hi, bn, mr, te, ta, gu, kn, ml, pa, or, as, ur]
tags: [gst, india, tax, finance, multilingual, indic, rag, adaption, autoscientist, lora]
datasets: [{DATA_REPO}]
pipeline_tag: text-generation
---

# GST Saathi {VN}: India's current GST rates, asked in 13 languages, on a 2B model

**GST Saathi** answers "what is the GST on X?" the way Indian shopkeepers, traders and accountants ask it, in
English, Hinglish and **12 Indian languages in their own scripts** (Hindi, Bengali, Marathi, Telugu, Tamil,
Gujarati, Kannada, Malayalam, Punjabi, Odia, Assamese, Urdu), using the rates **in force on 17 December 2026**,
with the CGST/SGST/IGST split, HSN code and the notification it comes from.

India's GST was overhauled on **22 September 2025** (Notification 9/2025-Central Tax (Rate)) and has kept
changing: tobacco and biris on 1 Feb 2026, drinks tariff codes on 1 May 2026, retreaded tractor tyres,
seaweed fertilisers and psyllium seeds on **1 Nov 2026**. General models answer from memory and get roughly
half of the current rates wrong, even at 31B or 397B parameters (below). GST Saathi answers from the official
entries instead, and was adapted for that with [Adaption](https://adaptionlabs.ai)'s Adaptive Data and
AutoScientist.

{NEW_V7}{LINKS}
{SHOTS}{APP}## What v3 fixes

The official rate table is in English. A question typed or spoken in Devanagari, Tamil, Bengali or any other
Indian script shares almost no words with it, so keyword search finds the right entry only
**{p(v2app['found'])}** of the time and the model is left answering from memory. v3 teaches the 2B model a
first step: **write the goods as a short English search query**, then answer from the entries that query finds,
**in the language of the question**.
{SEARCH_NOTE}
## Results: {n_test_native:,} held-out questions in 12 Indian languages (new benchmark)
{chr(10) + "![Correct GST rate on 300 questions in 12 Indian scripts](results.png)" + chr(10) if (out / "results.png").exists() else ""}
The {len(test)} held-out test questions were translated into 12 languages with Adaption's translate
({n_test_native:,} questions, released in the dataset). Scored on 25 per language ({v3['n']} questions, same
sample for every setup), 8-bit, greedy. "Right entry found" = the correct entry is among the 5 the model sees.
"Answer in the user's script" = the rate line and the closing note are written in the script of the question
(the HSN code, the official entry text and the notification stay exactly as published). The two hosted models
answer closed-book, asked for one fixed line ("GST: x% | HSN: code") per question; they cannot see the entries.

| Setup | Correct GST rate | Correct HSN heading | Right entry found | Answer in the user's script |
|---|---|---|---|---|
{rows_nat}

- **{VN} vs the app before it: {p(v2app['rate'])} → {p(v3['rate'])} correct rates** on questions in Indian scripts,
  because the right entry is now found {p(v3['found'])} of the time instead of {p(v2app['found'])}.
- **{VN} vs the base model running the same pipeline: {p(base3['rate'])} → {p(v3['rate'])}.** The base model's
  own rewrites find the right entry {p(base3['found'])} of the time; adaptation is what makes the pipeline work.
{V5_BULLET}- Large general models answering alone stay near half: Gemma 4 31B {p(nat['frontier_gemma-4-31b-it']['rate'])},
  Qwen 3.5 397B {p((nat.get('frontier_qwen3.5-397b') or {}).get('rate'))}.

Correct rate by language (25 questions each):

{per_lang_head}
{per_lang}

## Results: {len(test)} held-out questions in English and Hinglish

| Setup | Correct GST rate | Rate on items changed in 2026 | Correct HSN heading |
|---|---|---|---|
{rows_en}

On English and Hinglish, {VN} gets {p(v3en['rate'])} of rates right ({EN_DIFF} v2's
{p(v2rag['rate'])}) and the HSN heading {p(v3en['hsn'])} of the time (v2: {p(v2rag['hsn'])}), while adding the 12 languages. HSN heading = the first 4 digits of the entry's
HSN appear in the answer, over test items that have an HSN code. Every prediction is in `eval/`.

AutoScientist win rate vs the base model on its own held-out evaluation: {VN} **{p(runs[REL]['best_win_rate'])}**
({"v5 " + p(runs['v5']['best_win_rate']) + ", " if REL in ("v6", "v7") else ""}{"v3 " + p(runs['v3']['best_win_rate']) + ", " if REL in ("v31", "v5", "v6", "v7") else ""}v2 {p(runs['v2']['best_win_rate'])}, v1 {p(runs['v1']['best_win_rate'])}).{V7_WHY}{V31_TRIED}{V4_TRIED}{V6_TRIED}{f"{chr(10)}{chr(10)}A Qwen3.5-4B run on the v3 data had a win rate of only {p(run4['best_win_rate'])} against its own (stronger) base model, and the 4B model does not fit the 4 GB laptop GPU the app targets, so it is not released." if run4 and run4.get('best_win_rate') else ""}
{MESSY}{MESSY_NAT}{BILLS}{RANK_UPDATE}{QUALITY}{SEARCH_TRIED}
## How it was built

1. **Ground truth.** The goods rate schedules of Notification 9/2025 and the exemptions of Notification
   10/2025 were parsed into a {len(table):,}-entry table and amended by Notifications 19/2025, 01/2026, 02/2026
   and 03/2026. Every entry keeps its schedule, serial number, notification and start date.
2. **Seed data** generated from the table (each label traces to a notification entry).
3. **Adaptive Data (v2).** 2,000 seed rows adapted with a Blueprint (answer format, never change a rate, HSN or
   notification; shopkeeper-style questions) and 316 rows each translated into Hindi, Tamil, Bengali, Marathi,
   Telugu and Gujarati. Every adapted answer was checked against the table and replaced if any rate, HSN or
   cited notification differed.
4. **Adaptive Data (v3).** The held-out test set was translated into 12 languages with Adaption's translate
   (the multilingual benchmark above). 1,200 more training pairs in Kannada, Malayalam, Punjabi, Odia,
   Assamese and Urdu were translated with Gemma 4 31B hosted by Adaption; a pair was kept only if every rate,
   the HSN and the notification numbers survived translation (all 1,200 did).
5. **Two tasks, trained the way the app runs them.** `rewrite`: question in any language → the goods as an
   English search query (the query is the entry's own description, which finds the right entry for 99.7% of
   the training questions). `grounded`: the 5 entries the search finds (always including the right one,
   shuffled so the model reads them instead of trusting rank 1; 4% with no matching entry, where the answer
   says so) + question → the verified answer in the question's language.
   {len(train):,} rows ({", ".join(f"{k} {v:,}" for k, v in tasks.items())}; {lang_txt}).
{V31_NOTE}{V4_NOTE}{V5_NOTE}{V6_NOTE}{V7_NOTE}{"6. **Visualize** was used to inspect the data (screenshots in `visualize/`)." + chr(10) if has_vis else ""}{7 if has_vis else 6}. **AutoScientist** trained the LoRA on Qwen/Qwen3.5-2B (instruction SFT, r=16, 2 epochs, lr 2e-4).
   Run id: `{state.get(f'run_{REL}_id', 'n/a')}`.
{f"   The same data on Qwen3.5-4B: run `{state.get('run_v3_4b_id')}`." + chr(10) if run4 else ""}
## Use

The app ({GITHUB}) runs the full pipeline: rewrite (for Indian scripts) → search → answer → verify against
the table. Both prompts are in `app/rag.py`; the model expects them as a single user turn:

```python
REWRITE = {REWRITE_V3!r}
PROMPT = {SYSTEM_V3!r} + "\\n\\n" + entries + "\\n\\nQuestion: " + question
# entries: "Official entries:\\n[1] <description> | HSN: <hsn> | GST: <rate> | Schedule <s>, S. No. <n>,
#          Notification No. <source>, in force from <date>\\n[2] ..."   (5 lines, see app/rag.py format_entries)
```

```python
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-2B")
model = PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(
    "Qwen/Qwen3.5-2B", dtype=torch.bfloat16, device_map="auto"), "{MODEL_REPO}")
msgs = [{{"role": "user", "content": REWRITE.format(q="रीट्रेडेड ट्रैक्टर टायर पर अभी कितना GST है?")}}]
enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True,
                              enable_thinking=False).to(model.device)
out = model.generate(**enc, max_new_tokens=24, do_sample=False)
print(tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True))  # English search query
```

The adapter at the repo root is for `AutoModelForCausalLM` (text-only Qwen3.5); `multimodal_keys/` holds
AutoScientist's original adapter for `Qwen3_5ForConditionalGeneration`. Runs in bf16 or 8-bit (about 3 GB of
GPU memory). {"Earlier releases: **v5** on the `v5` branch, **v3** on the `v3` branch and **v2** on the `v2` branch of this repo." if REL in ("v6", "v7") else "Earlier releases: **v3** on the `v3` branch and **v2** on the `v2` branch of this repo." if REL == "v5" else "**v2** is kept on the `v2` branch of this repo."}

## Limitations

- Use it **with the official entries** (as the app does); answering alone it is wrong more often than right.
{script_note}
- Goods only (not services), central notifications as of 17 Dec 2026.
- Multilingual results are on Adaption's machine translations of the test questions, 25 per language{LIMIT_ML}.
- Generic entries ("other goods of chapter X") are hard to match from a product name; check borderline cases
  with a GST practitioner. Not tax advice.

## Sources

Notifications 9/2025, 10/2025, 19/2025-Central Tax (Rate) and 01/2026, 02/2026, 03/2026-Central Tax (Rate),
Ministry of Finance, Government of India.
"""
(out / "README.md").write_text(card)

BILL_FILES = ("- `bills/` and `bills_printed/`: the bill-check benchmark, 60 photographed supplier bills each (`bill_NNN.jpg`) "
              "with their answer keys (`bill_NNN.json`: seller and buyer GSTIN, date, IGST or CGST+SGST, and every line with its "
              "`entry_id`, HSN, taxable value, the GST % charged, the rate in force and whether it is wrong). Every item is a "
              "held-out test entry; fictional sellers; made by `scripts/make_bills.py`. `bills_printed/` uses the item names "
              "in `bill_item_names.csv`. `bills_dev/`: 21 bills from entries outside the test set, used only to choose "
              "the reading prompt.\n"
              "- `bill_item_names.csv`: item names as suppliers print them, written by Adaptive Data from the official "
              "descriptions and read by hand (`entry_id`, `short_name`, `bill_name`). `bill_item_names_dev.csv`: the same "
              "for 150 entries outside the test set (149 kept, not reviewed), used only to choose how the bill check asks "
              "about a line. `bill_item_names_train.csv`: the same for 879 more entries outside the test set (863 kept, "
              "not reviewed), the source of v7's bill-line training rows (`train_v7.csv`).\n"
              if (ROOT / "data/bills_printed").exists() else "")
data_card = f"""---
license: cc-by-4.0
language: [en, hi, bn, mr, te, ta, gu, kn, ml, pa, or, as, ur]
tags: [gst, india, tax, finance, multilingual, indic, benchmark]
size_categories: [10K<n<100K]
---

# GST rates in force in India (17 Dec 2026), a 13-language GST benchmark, and GST Saathi training data

- `rate_table.csv`: {len(table):,} goods entries with GST/CGST/SGST/IGST rate, HSN, description, schedule,
  serial number, notification, start date and 2026 change notes (Notifications 9/2025 and 10/2025 as amended
  by 19/2025, 01/2026, 02/2026 and 03/2026).
- `test.csv`: {len(test)} held-out questions with gold rate, HSN and entry.
- `test_multilingual.csv`: the same questions translated into 12 Indian languages with Adaption's translate
  ({n_test_native:,} rows): `question`, `lang`, `entry_id`, gold `gst_rate` and `hsn`, `english_question`, and
  `answer` (Adaption's translation of the reference answer; score against the gold columns).
- `test_messy.csv`: {_nm} of the English test questions rewritten by Adaption's Adaptive Data the way shopkeepers
  type them on WhatsApp (romanized Hinglish, typos, shorthand): `prompt`, `original_question`, `entry_id`, gold
  `gst_rate` and `hsn`.
{"- `test_messy_native.csv`: " + str(int(_mnl.sum())) + " of the Indian-script questions the benchmark scores, rewritten by Adaptive Data the way people type on WhatsApp in their own script: `prompt`, `original_question`, `lang`, `entry_id`, gold `gst_rate` and `hsn`." + chr(10) if MESSY_NAT else ""}{"- `train_" + REL + ".csv`: " + f"{len(train):,}" + " " + REL + " training rows (the released model; same columns as `train_v3.csv`)." + chr(10) if REL in ("v5", "v6", "v7") else ""}{"- `train_v5.csv`: the v5 training rows." + chr(10) if REL in ("v6", "v7") else ""}{"- `train_v6.csv`: v6 training rows (v5 + WhatsApp-style questions written by Adaptive Data; tried and not released, see the model card)." + chr(10) if REL in ("v5", "v7") and V6_TRIED else ""}{BILL_FILES}- `train_v3.csv`: {len(train3):,} v3 training rows (`task` = `rewrite` or `grounded`, `lang`).{chr(10) + "- `answer_templates.json`: the rate-split and note templates in 12 languages used to generate the native-script answers." if REL == "v31" else ""}
- `train.csv`: the v2 training rows (`src` = `seed` or `adaption`).

Model: [{MODEL_REPO}](https://huggingface.co/{MODEL_REPO}) · Every benchmark answer: [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi) · Code: {GITHUB}. Not tax advice.
"""
(out / "DATASET_README.md").write_text(data_card)
print("wrote", out / "README.md")
print("native:", {t: (round(s["rate"] * 100, 1) if s else None) for t, s in nat.items()})
print("english v3:", v3en)
