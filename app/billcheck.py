"""Bill check: read a supplier's bill from a photo, then check every line against the law on the bill's date.

1. read:  the same Qwen3.5-2B reads the photo (its own vision encoder; Model.read_image) into JSON: seller, GSTIN,
          invoice number, date and the item lines. Each line's printed GST % is cross-checked against its tax
          amount (tax / taxable value), which catches a misread rate.
2. check: each line goes through the adapted model's normal pipeline (search the official entries, answer, verify
          against the table), and the charged rate is compared with the rate in force on the bill date
          (crm.rate_on). Over- or under-charged lines get the rupee difference.
3. bill:  the seller's GSTIN check digit, and CGST+SGST (same state) vs IGST (another state).

The person sees the lines the model read, can correct them, and only then checks them. Nothing here is tax advice:
the result says which official entry it relied on.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date as _date

from . import crm
from .rates import fmt_rate, table

# The first reading format, kept for scripts/bill_prompt_dev.py: without quantity and unit price the model sometimes
# copies the unit price as the taxable value (21 dev bills: taxable value right on 79 of 93 lines, 92 with READ_PROMPT).
READ_PROMPT_LINE = """Copy this GST bill in exactly this format:
SELLER: <seller name>
SELLER GSTIN: <seller GSTIN>
BUYER GSTIN: <buyer GSTIN>
INVOICE NO: <invoice number>
DATE: <invoice date as printed>
TAX: <IGST or CGST+SGST>
ITEMS:
<item description> | <HSN> | <taxable value> | <GST %> | <GST amount of the line>
One line per item, in the bill's order. Copy names, codes and numbers exactly as printed. Write - for anything the
bill does not show."""
# How the model reads a bill photo: quantity and unit price have their own places on each line, so the unit price is not
# copied as the taxable value, and quantity x price cross-checks it (fix_taxable). IGST or CGST + SGST is asked
# separately (TAX_PROMPT). Chosen on 21 bills made from entries outside the test set (eval/bills/prompt_dev.json).
READ_PROMPT = """Copy this GST bill in exactly this format:
SELLER: <seller name>
SELLER GSTIN: <seller GSTIN>
BUYER GSTIN: <buyer GSTIN>
INVOICE NO: <invoice number>
DATE: <invoice date as printed>
ITEMS:
<item description> | <HSN> | <quantity> | <price per unit> | <taxable value of the line> | <GST %> | <GST amount of the line>
One line per item, in the bill's order. Copy names, codes and numbers exactly as printed. Write - for anything the
bill does not show."""
HEAD_KEYS = {"seller": "seller", "seller gstin": "seller_gstin", "buyer gstin": "buyer_gstin", "invoice no": "invoice_no",
             "invoice number": "invoice_no", "invoice": "invoice_no", "date": "date", "tax": "tax_type"}

# Asked on its own: in the reading above the model writes the tax amount where the kind of tax is asked.
TAX_PROMPT = "Which GST does this bill charge: IGST, or CGST and SGST? Answer with exactly one of: IGST, CGST+SGST."

SLABS = (0.0, 0.25, 1.5, 3.0, 5.0, 12.0, 18.0, 28.0, 40.0)
ABOLISHED = {12.0: "12%", 28.0: "28%"}  # slabs folded into 5% / 18% / 40% from 22 Sep 2025
OVERHAUL = "2025-09-22"


def parse_json(text: str | None) -> dict | None:
    """The first JSON object in a model reply (tolerates ```json fences, trailing commas, // comments)."""
    if not text:
        return None
    t = re.sub(r"```(?:json)?", "", text)
    start = t.find("{")
    if start < 0:
        return None
    depth, end = 0, None
    for i, ch in enumerate(t[start:], start):
        depth += ch == "{"
        depth -= ch == "}"
        if depth == 0:
            end = i + 1
            break
    body = t[start:end] if end else t[start:] + "}" * max(depth, 0)
    for candidate in (body, re.sub(r",\s*([}\]])", r"\1", re.sub(r"//[^\n]*", "", body))):
        try:
            out = json.loads(candidate)
            return out if isinstance(out, dict) else None
        except json.JSONDecodeError:
            continue
    return None


_TOTALS = re.compile(r"^(?:sub\s*-?\s*total|grand\s*total|total(?:\s+(?:amount|value|tax|gst|taxable(?:\s+value)?))?"
                     r"|taxable(?:\s+(?:value|amount|total))?|net\s+(?:amount|payable|total)|amount\s+payable"
                     r"|[cs]gst|igst|utgst|cess|gst(?:\s+total)?|round(?:ing)?\s*-?\s*off)(?:\s*[@(].*|\s+\d.*)?$", re.I)
_HSN_CELL = re.compile(r"^\d{4}(?:\s?\d{2}){0,2}$")


def _blank(v):
    return None if v is None or v.strip() in ("", "-", "—", "null", "None") else v.strip()


def item_row(cells: list[str]) -> dict:
    """One item row of the reading as fields. READ_PROMPT asks for 7 columns (item | HSN | qty | unit price | taxable |
    GST % | GST amount), but the model sometimes leaves out a column it has nothing for (the HSN, or the GST amount on
    a receipt that prints none) or swaps two: the cell with % is the rate, the one after it the GST amount, and among
    the numbers before it quantity x unit price = taxable value tells which is which."""
    desc, rest = cells[0], cells[1:]
    if len(cells) >= 7 and ("%" in cells[5] or not any("%" in c for c in rest)):
        return {"description": desc, "hsn": _blank(cells[1]), "qty": _blank(cells[2]), "price": _blank(cells[3]),
                "taxable": _blank(cells[4]), "gst_rate": _blank(cells[5]), "tax": _blank(cells[6])}
    ri = next((i for i, c in enumerate(rest) if "%" in c), None)
    if ri is None:  # the old 5-column reply: item | HSN | taxable | GST % | GST amount
        rest += [""] * (4 - len(rest))
        return {"description": desc, "hsn": _blank(rest[0]), "taxable": _blank(rest[1]), "gst_rate": _blank(rest[2]),
                "tax": _blank(rest[3])}
    before, after = [], rest[ri + 1:]
    for c in rest[:ri]:  # "50 x 20.75": quantity and unit price in one cell
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX×*]\s*([\d,]+(?:\.\d+)?)\s*", c)
        before += [m.group(1), m.group(2)] if m else [c]
    hsn = None
    first = re.sub(r"^\s*HSN\s*[:.]?\s*", "", before[0], flags=re.I) if before else ""
    if before and (_blank(first) is None or (_HSN_CELL.match(first.strip()) and len(before) >= 2)):
        hsn, before = _blank(first), before[1:]
    vals = [num(c) for c in before]
    qty = price = taxable = None
    if len(vals) >= 3 and all(v is not None for v in vals[:3]):
        import itertools
        fit = [(q, p_, t) for q, p_, t in itertools.permutations(vals[:3])
               if q > 0 and abs(q * p_ - t) <= max(0.05, 0.005 * t)]
        fit.sort(key=lambda x: (abs(x[0] - round(x[0])) > 1e-9, x[0]))  # a whole-number quantity first
        qty, price, taxable = fit[0] if fit else vals[:3]
    elif len(vals) == 2:
        qty, taxable = vals
    elif len(vals) == 1:
        taxable = vals[0]
    tax = _blank(after[0]) if after else None
    f = lambda v: None if v is None else f"{v:g}" if isinstance(v, float) else v  # noqa: E731
    return {"description": desc, "hsn": hsn, "qty": f(qty), "price": f(price), "taxable": f(taxable),
            "gst_rate": _blank(rest[ri]), "tax": tax}


def parse_reply(text: str | None) -> dict | None:
    """The model's reading of a bill (the READ_PROMPT format; a JSON reply is accepted too) as a raw dict."""
    if not text:
        return None
    if text.lstrip().startswith(("{", "```json")):
        return parse_json(text)
    out: dict = {"lines": []}
    for raw in text.splitlines():
        line = raw.strip().strip("`").strip()
        if not line:
            continue
        if "|" in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) < 4 or cells[0].lower().strip("<>") in ("item description", "description", "item", "items") \
                    or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue  # a header or a markdown separator row
            if _TOTALS.match(cells[0].strip(" *:")):
                continue  # the bill's totals block (TAXABLE, CGST, SGST, TOTAL), copied as rows on receipts
            out["lines"].append(item_row(cells))
            continue
        m = re.match(r"^([A-Za-z .]+?)\s*:\s*(.*)$", line)
        if m and m.group(1).strip().lower().rstrip(".") in HEAD_KEYS:
            v = m.group(2).strip()
            out[HEAD_KEYS[m.group(1).strip().lower().rstrip(".")]] = None if v in ("", "-", "—") else v
    return out if out["lines"] or len(out) > 1 else parse_json(text)


def num(x) -> float | None:
    """'1,23,456.00', '₹ 450', '18%', 450 -> float; anything else -> None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = re.sub(r"[₹,\s%]|Rs\.?|INR", "", str(x), flags=re.I)
    m = re.match(r"^-?\d+(?:\.\d+)?$", s)
    return float(s) if m else None


def nearest_slab(r: float | None, tol: float = 0.35) -> float | None:
    if r is None:
        return None
    best = min(SLABS, key=lambda s: abs(s - r))
    return best if abs(best - r) <= tol else None


def line_rate(line: dict) -> tuple[float | None, str | None]:
    """The rate charged on a line: the printed %, unless the tax amount says otherwise (a misread digit)."""
    printed = num(line.get("gst_rate"))
    taxable, tax = num(line.get("taxable")), num(line.get("tax"))
    implied = nearest_slab(100 * tax / taxable) if tax is not None and taxable and taxable > 0 else None
    half = printed is not None and implied is not None and abs(2 * implied - printed) < 0.01  # CGST alone was read
    if implied is not None and not half and (printed is None or nearest_slab(printed, 0.01) != implied):
        return implied, "from the tax amount on the line"
    if printed is None:
        return None, None
    return printed, None


def fix_taxable(qty, price, taxable, rate, tax):
    """(taxable, tax, note). The model sometimes copies the unit price as the line's taxable value (and the GST of one
    unit with it); quantity x price and the GST amount on the line decide which is right."""
    if qty is None or price is None or qty <= 0 or price <= 0:
        return taxable, tax, None
    qp = round(qty * price, 2)
    if taxable is None:
        return qp, tax, "taxable value = quantity × price"
    if abs(taxable - qp) <= max(0.02, 0.001 * qp):
        return taxable, tax, None
    fits = lambda c: rate is not None and tax is not None and c > 0 and abs(c * rate / 100 - tax) <= max(0.06, 0.01 * tax)  # noqa: E731
    if fits(qp) and not fits(taxable):
        return qp, tax, "taxable value = quantity × price"
    if qty > 1 and abs(taxable - price) <= 0.01:
        return qp, (round(tax * qty, 2) if fits(taxable) else tax), "taxable value = quantity × price"
    return taxable, tax, None


def iso_date(x) -> str | None:
    """YYYY-MM-DD from '2026-12-07', '07-12-2026', '07/12/26', '7 Dec 2026'."""
    if not x:
        return None
    s = str(x).strip()
    try:
        return _date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        pass
    m = re.match(r"^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})$", s)
    if m:
        d, mo, y = (int(g) for g in m.groups())
        y += 2000 if y < 100 else 0
        try:
            return _date(y, mo, d).isoformat()
        except ValueError:
            return None
    m = re.match(r"^(\d{1,2})\s*([A-Za-z]{3})[A-Za-z]*\.?,?\s*(\d{4})$", s)
    if m:
        months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
        if m.group(2).lower() in months:
            try:
                return _date(int(m.group(3)), months.index(m.group(2).lower()) + 1, int(m.group(1))).isoformat()
            except ValueError:
                return None
    return None


def clean_gstin(x) -> str | None:
    if not x:
        return None
    g = re.sub(r"[^0-9A-Z]", "", str(x).upper())
    return g or None


def normalise(raw: dict | None) -> dict:
    """The model's JSON as the bill the person reviews: typed numbers, ISO date, GSTINs, rate cross-check."""
    raw = raw or {}
    lines = []
    for ln in raw.get("lines") or []:
        if not isinstance(ln, dict):
            continue
        desc = str(ln.get("description") or "").strip()
        if not desc:
            continue
        qty, price = num(ln.get("qty")), num(ln.get("price"))
        taxable, tax, fixed = fix_taxable(qty, price, num(ln.get("taxable")), num(ln.get("gst_rate")), num(ln.get("tax")))
        rate, note = line_rate({**ln, "taxable": taxable, "tax": tax})
        hsn = re.sub(r"\D", "", str(ln.get("hsn") or ""))[:8]
        lines.append({"description": desc[:160], "hsn": hsn if len(hsn) >= 4 else "", "qty": qty, "price": price,
                      "taxable": taxable, "tax": tax, "rate": rate, "rate_note": note or fixed})
    tt = str(raw.get("tax_type") or "").upper()
    return {"seller": str(raw.get("seller") or "").strip()[:120] or None,
            "seller_gstin": clean_gstin(raw.get("seller_gstin")), "buyer_gstin": clean_gstin(raw.get("buyer_gstin")),
            "invoice_no": str(raw.get("invoice_no") or "").strip()[:40] or None, "date": iso_date(raw.get("date")),
            "tax_type": "IGST" if "IGST" in tt else ("CGST+SGST" if "CGST" in tt or "SGST" in tt else None),
            "lines": lines, "total": num(raw.get("total"))}


def bill_warnings(bill: dict, own_gstin: str | None = None) -> list[dict]:
    """Checks that need no model: GSTIN check digits, tax type for the states, the abolished slabs."""
    out = []
    g = bill.get("seller_gstin")
    if g and not crm.valid_gstin(g):
        out.append({"kind": "gstin", "text": f"The seller's GSTIN {g} fails its check digit: a typo or a GSTIN that "
                    "does not exist. Input tax credit needs the supplier's correct GSTIN; verify it on the GST portal."})
    elif not g:
        out.append({"kind": "gstin", "text": "No seller GSTIN was read from the bill. A tax invoice must show it."})
    b = bill.get("buyer_gstin")
    if b and own_gstin and b != own_gstin:
        out.append({"kind": "buyer", "text": f"The bill is made out to GSTIN {b}, not yours ({own_gstin}): "
                    "you cannot claim its input tax credit until the supplier corrects it."})
    if g and b and crm.GSTIN_RE.match(g) and crm.GSTIN_RE.match(b) and bill.get("tax_type"):
        same = g[:2] == b[:2]
        if same and bill["tax_type"] == "IGST":
            out.append({"kind": "tax_type", "text": f"Seller and buyer are both in {crm.STATES.get(g[:2], g[:2])}, so "
                        "the bill should charge CGST + SGST, not IGST."})
        if not same and bill["tax_type"] == "CGST+SGST":
            out.append({"kind": "tax_type", "text": f"The seller is in {crm.STATES.get(g[:2], g[:2])} and the buyer in "
                        f"{crm.STATES.get(b[:2], b[:2])}: an inter-state sale is charged IGST, not CGST + SGST."})
    d = bill.get("date")
    if d and d > _date.today().isoformat():
        out.append({"kind": "date", "text": f"The bill date {d} is in the future: check the date that was read."})
    return out


def judge(charged: float | None, law: float | None, taxable: float | None, when: str | None) -> dict:
    """Verdict for one line: ok / over / under / unknown, with the rupee difference."""
    if charged is None or law is None:
        return {"verdict": "unknown", "difference": None, "note": None}
    diff = round((taxable or 0) * (charged - law) / 100, 2) if taxable else None
    note = None
    if charged in ABOLISHED and charged != law and (when or OVERHAUL) >= OVERHAUL:
        note = f"The {ABOLISHED[charged]} slab was removed on 22 Sep 2025 (GST 2.0)."
    if abs(charged - law) < 0.01:
        return {"verdict": "ok", "difference": 0.0, "note": None}
    return {"verdict": "over" if charged > law else "under", "difference": diff, "note": note}


_UNIT = r"(?:KGS?|GMS?|GRAMS?|G|LTRS?|LITRES?|L|ML|MTRS?|M|PCS|PC|NOS|NO|PAIRS?|PR|SETS?|SQM|FT|INCH|MM|CM|PKTS?)"
_PACK_WORD = r"(?:PKTS?|PACKETS?|BAGS?|BTLS?|BOTTLES?|TINS?|BOX(?:ES)?|NOS|PCS|PAIRS?|PR|ROLLS?|COILS?|SETS?)"
_PACK = re.compile(rf"(?:[\s,(]+(?:\d+(?:\.\d+)?\s*{_UNIT}\b|{_PACK_WORD}\b)\)?)+$", re.I)
_UNIT_ONLY = {"NOS", "PCS", "PKT", "PKTS", "PR", "BTL", "BTLS"}  # dropped even without a number


_ABBR = {"LED", "LPG", "CNG", "PNG", "HDPE", "LDPE", "PET", "ABS", "UPS", "CFL", "MDF", "RCC", "HSD", "ATF", "LCD", "USB",
         "CCTV", "GI", "MS", "SS", "CI", "PP", "PU", "AC", "DC", "TV", "PVC", "UPVC", "CPVC", "FRP", "GRP", "RO", "UV"}


def plain_case(desc: str) -> str:
    """'NAVIGATIONAL COMPASS 1 NOS' -> 'Navigational compass 1 NOS': bills print items in capitals, which the model
    reads as a name no entry matches. Abbreviations (SS, MS, PVC, LED) and words without a vowel keep their capitals."""
    letters = [c for c in desc if c.isalpha()]
    if len(letters) < 4 or sum(c.isupper() for c in letters) < 0.8 * len(letters):
        return desc

    def word(w):
        core = re.sub(r"[^A-Za-z]", "", w)
        if core.upper() in _ABBR or (core and not re.search(r"[AEIOU]", core.upper())) or re.search(r"\d", w):
            return w
        return w.lower()
    out = " ".join(word(w) for w in desc.split())
    return out[:1].upper() + out[1:]


def drop_pack(desc: str) -> str:
    """'CONDENSED MILK 400G TIN' -> 'CONDENSED MILK': the pack size and unit at the end of a bill line. A word alone
    ('Unwrought tin') stays unless it can only be a unit (NOS, PCS, PKT)."""
    desc = re.sub(r"\s+\d+\s*[Xx×*]\s*\d+(?:\s*[Xx×*]\s*\d+)?\s*(?:FT|MM|CM|M|INCH|IN)?\b\.?$", "", desc).strip() or desc
    m = _PACK.search(desc)
    if not m:
        return desc
    tail = m.group(0)
    if not re.search(r"\d", tail) and not {w.upper() for w in re.findall(r"[A-Za-z]+", tail)} <= _UNIT_ONLY:
        return desc
    cut = desc[:m.start()].strip(" ,-(")
    return cut if len(cut) >= 3 else desc


def clean_name(desc: str, hsn: str | None = None) -> str:
    """The item as the model is asked about it: no trailing pack size, size or repeated HSN; capitals to normal case."""
    code = re.sub(r"\D", "", hsn or "")
    if len(code) >= 4:  # the HSN printed again at the end of the name: "TRACTOR WHEEL RIM 8708"
        desc = re.sub(rf"[\s,(-]+{code[:4]}(?:\s?\d{{2}}){{0,2}}\)?$", "", desc).strip() or desc
    return plain_case(drop_pack(desc))


def line_question(desc: str, hsn: str | None) -> str:
    # without the pack size, in normal case: printed in capitals with "5 KG", "1 NOS" or "PKT" at the end, the model
    # said no entry matched on 43 of 60 lines from entries outside the test set; cleaned up, on 2 (eval/bills/case_dev.json)
    return f"What is the GST rate on {clean_name(desc, hsn)}" + (f" (HSN {hsn})" if hsn else "") + "?"


# BILL_CHOOSE: "on" (adapter on), "base" (adapter off for the pick) or "off". CHOOSE_NOTE
CHOOSE = os.getenv("BILL_CHOOSE", "on")
CHOOSE_PROMPT = """A supplier's bill lists this item: "{item}"{hsn}.
Which of these entries of India's official GST rate table is this item?
{options}
Answer with the number of the entry only, or 0 if none of them is this item."""


def choose_entry(model, desc: str, hsn: str | None, cands: list[dict], adapter: bool = True) -> dict | None:
    """When the model's answer matched no entry: ask it which of the closest entries the item is (or none)."""
    if not cands or model is None or not model.ready:
        return None
    opts = "\n".join(f"{i}. {c['description'][:300]} (HSN {c['hsn']})" for i, c in enumerate(cands, 1))
    q = CHOOSE_PROMPT.format(item=desc, hsn=f" (HSN {hsn})" if hsn else "", options=opts)
    reply = model._chat([{"role": "user", "content": q}], 4, adapter=adapter)
    m = re.match(r"\s*(\d)", reply or "")
    k = int(m.group(1)) if m else 0
    return cands[k - 1] if 1 <= k <= len(cands) else None


def check_line(model, line: dict, when: str | None) -> dict:
    """One bill line through the adapted model's pipeline, then the law on the bill date."""
    from .model import ground_answer, verify
    q = line_question(line["description"], line.get("hsn"))
    answer, secs, query = (None, 0.0, None)
    if model is not None and model.ready:
        answer, secs, query = model.generate(q, short=True)  # the rate and HSN are what is checked
    out = verify(table(), q, answer, query)
    if model is not None and model.ready and out.get("status") == "unverified" and line.get("hsn"):
        # no entry matched: ask once more without the HSN code (chosen on 150 lines outside the test set:
        # eval/bills/wording_dev.json, 136 -> 137 rates right, no line left unanswered)
        q2 = line_question(line["description"], None)
        a2, s2, query2 = model.generate(q2, short=True)
        secs += s2
        out2 = verify(table(), q2, a2, query2)
        if out2.get("status") != "unverified":
            q, answer, query, out = q2, a2, query2, out2
    entry = out.get("verified_entry") or (out.get("suggested_entry") if out.get("status") in ("mismatch", "table_only") else None)
    status = out.get("status")
    if entry is None and CHOOSE != "off":
        # still no entry: the model picks one of the three closest entries, or none (CHOOSE_NOTE)
        pick = choose_entry(model, clean_name(line["description"], line.get("hsn")), line.get("hsn"),
                            (out.get("matches") or [])[:3], adapter=CHOOSE != "base")
        if pick:
            entry, status = pick, "chosen"
    law, known = (crm.rate_on(entry, when) if when else (float(entry["gst_rate"]), True)) if entry else (None, False)
    charged = num(line.get("rate"))
    res = judge(charged, law, num(line.get("taxable")), when)
    if entry is None:
        # the closest entries the search found, for the person to pick from (often two entries that differ only by a
        # condition: packed or loose, up to 350 cc or above)
        cands = [crm.entry_brief(e) for e in (out.get("matches") or [])[:3]]
        res = {"verdict": "unknown", "difference": None, "note": "No official entry matched this line with confidence.",
               "candidates": [{**c, "law_rate": crm.rate_on(c, when)[0] if when else c["gst_rate"]} for c in cands if c]}
    return {**res, "status": status, "charged": charged, "law_rate": law,
            "law_rate_label": fmt_rate(law) if law is not None else None, "law_known": known,
            "entry": crm.entry_brief(entry), "answer": ground_answer(answer, out.get("verified_entry")),
            "search_query": query, "seconds": round(secs, 2)}


def summary(results: list[dict]) -> dict:
    over = sum(r["difference"] for r in results if r["verdict"] == "over" and r["difference"])
    under = -sum(r["difference"] for r in results if r["verdict"] == "under" and r["difference"])
    return {"lines": len(results), "ok": sum(r["verdict"] == "ok" for r in results),
            "over": sum(r["verdict"] == "over" for r in results), "under": sum(r["verdict"] == "under" for r in results),
            "unknown": sum(r["verdict"] == "unknown" for r in results),
            "overcharged": round(over, 2), "undercharged": round(under, 2)}


def _inr(x: float) -> str:
    s = f"{abs(x):,.2f}"  # Indian grouping for the message: 1,23,456.00
    whole, frac = s.replace(",", "").split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        whole = f"{head},{tail}"
    return f"₹{whole}.{frac}"


def credit_note_text(bill: dict, results: list[dict]) -> str | None:
    """A message to the supplier asking for a credit note (overcharged lines) or a fresh invoice (wrong GSTIN).
    The person sends it themselves; nothing is sent from here."""
    over = [(ln, r) for ln, r in zip(bill.get("lines") or [], results) if r["verdict"] == "over"]
    under = [(ln, r) for ln, r in zip(bill.get("lines") or [], results) if r["verdict"] == "under"]
    if not over and not under:
        return None
    when = bill.get("date")
    ref = f"invoice {bill.get('invoice_no') or '(number)'}" + (f" dated {_date.fromisoformat(when).strftime('%d-%m-%Y')}" if when else "")
    out = [f"Dear {bill.get('seller') or 'Sir/Madam'},", "",
           f"In your {ref}, the GST charged on these items does not match the rate in force on the invoice date:"]
    for ln, r in over + under:
        e = r.get("entry") or {}
        src = f" ({e.get('schedule_label')}, S. No. {e.get('sno')}, Notification {e.get('source')})" if e else ""
        diff = f", a difference of {_inr(r['difference'])}" if r.get("difference") else ""
        out.append(f"- {ln['description']}{' (HSN ' + ln['hsn'] + ')' if ln.get('hsn') else ''}: charged "
                   f"{fmt_rate(r['charged'])}, applicable {fmt_rate(r['law_rate'])}{src}{diff}.")
    total = round(sum(r["difference"] or 0 for _, r in over), 2)
    out.append("")
    if over:
        out.append(f"Please issue a credit note for the excess GST of {_inr(total)}"
                   + (" and a revised invoice for the undercharged items." if under else "."))
    else:
        out.append("Please issue a revised invoice at the applicable rate, so the input tax credit matches.")
    out += ["", "Thank you."]
    return "\n".join(out)


def bill_from_raw(raw: str) -> dict:
    """The normalised bill from a saved reading (read_bill's raw text, with its "GST TYPE:" answer at the end)."""
    text, _, kind = (raw or "").partition("\nGST TYPE:")
    bill = normalise(parse_reply(text))
    if bill["tax_type"] is None and kind.strip():
        k = kind.upper()
        bill["tax_type"] = "IGST" if "IGST" in k else ("CGST+SGST" if "CGST" in k or "SGST" in k else None)
    return bill


def read_bill(model, image, prompt: str | None = None) -> tuple[dict, str, float]:
    """Read a bill photo with the model: every field and line, then IGST or CGST + SGST as a short second question.
    Returns (normalised bill, the model's raw text, seconds)."""
    raw, secs = model.read_image(image, prompt or READ_PROMPT)
    bill = normalise(parse_reply(raw))
    if bill["tax_type"] is None:
        kind, s2 = model.read_image(image, TAX_PROMPT, max_new_tokens=8)
        secs += s2
        k = kind.upper()
        bill["tax_type"] = "IGST" if "IGST" in k else ("CGST+SGST" if "CGST" in k or "SGST" in k else None)
        raw = f"{raw}\nGST TYPE: {kind.strip()}"
    return bill, raw, secs
