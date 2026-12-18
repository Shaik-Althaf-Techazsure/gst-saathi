"""Synthetic supplier bills with an answer key, for the bill-check benchmark.

  .venv/bin/python -I scripts/make_bills.py N OUTDIR [SEED] [--names FILE]

--names: item names as suppliers print them (scripts/bill_names.py: written by Adaption's Adaptive Data), used
instead of the short official names; only entries with a name are used (data/bills_printed).

Writes OUTDIR/bill_000.jpg + bill_000.json, ... Every line is a held-out test entry (data/processed/test.csv), so
no bill item was seen in training. About 30% of lines are charged a wrong rate, the mistakes suppliers actually
make after GST 2.0: an abolished 12% or 28% slab, the rate before a 2026 amendment, or a neighbouring slab.
About 10% of bills carry a GSTIN with a typo (its check digit fails). Three layouts (printed A4 invoice, thermal
receipt, plain table), photographed: small rotation, blur, uneven light and JPEG compression.
All businesses are fictional.
"""
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.crm import STATES, gstin_checksum  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
SELLERS = ["Sri Balaji Agencies", "Mahalakshmi Traders", "New India Trading Co.", "Ganesh Wholesale Mart", "Kaveri Distributors",
           "Shree Krishna Enterprises", "Annapurna Agencies", "Patel Brothers Trading Co.", "Noor General Suppliers",
           "Sai Ram Enterprises", "Vinayaka Distributors", "Royal Traders", "Jai Hind Wholesale", "Om Sakthi Agencies"]
STOP = {"or", "and", "the", "of", "from", "for", "with", "by", "in", "including", "a", "an", "to", "on", "whether", "other",
        "than", "not", "nor", "its", "their", "such", "as", "used", "being", "which", "that", "etc", "any", "solely", "wholly",
        "thereof", "principally", "made", "along", "continuously"}
BUYERS = ["Lakshmi Retail", "Arun Kirana Store", "Green Leaf Mart", "City Auto Spares", "Nandini Provision Store",
          "Kumar & Sons", "Fresh Basket", "Star Hardware", "Ambika Stores", "Metro Electricals"]
TOWNS = [("33", "Coimbatore"), ("29", "Hubballi"), ("27", "Nashik"), ("24", "Rajkot"), ("09", "Kanpur"), ("36", "Warangal"),
         ("32", "Thrissur"), ("19", "Asansol"), ("03", "Ludhiana"), ("08", "Jodhpur"), ("21", "Cuttack"), ("18", "Jorhat")]
SLABS = [0.0, 5.0, 18.0, 40.0]


# Where the words a short name drops decide the rate (dried or fresh, packed or loose, for sowing or not, engine size),
# the name keeps them; otherwise the bill could honestly mean an entry at another rate.
QUALIFIED = {
    "9/2025/I/26": "Dried dates, figs, mangoes",
    "9/2025/I/41": "Fennel, cumin seeds (spice)",
    "9/2025/I/51": "Wheat flour, packed & labelled",
    "9/2025/I/52": "Maize flour, packed & labelled",
    "9/2025/I/66": "Sunflower seeds (not for sowing)",
    "9/2025/I/259": "Photo film, exposed & developed",
    "9/2025/I/489": "Medical lab analysis instruments",
    "9/2025/II/546": "Motorcycle up to 350 cc",
    "9/2025/II/575": "Flow / level measuring instrument",
    "9/2025/II/576": "Chemical analysis instrument",
    "10/2025/EXEMPT/66": "Maize, loose (not packed)",
    "10/2025/EXEMPT/74": "Potato flour, loose",
    "10/2025/EXEMPT/81": "Rape seeds for sowing",
    "19/2025/III/15": "Tobacco refuse",
}


def short_name(desc: str) -> str:
    """A bill-style item name from an entry description."""
    d = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", desc)
    d = re.split(r";|:|, (?:whether|other than|including|of a kind|not |except|excluding|but )| - | – | by whatever| whether ", d)[0]
    d = re.sub(r"\s+,", ",", re.sub(r"\s+", " ", d)).strip(" ,.")
    words = d.split()
    while len(words) > 2 and (len(" ".join(words)) > 34 or words[-1].lower().strip(",") in STOP):
        words.pop()
    return " ".join(words).strip(" ,.").capitalize() if words else desc[:34]


def inr(x: float) -> str:
    """Indian digit grouping: 1,23,456.00"""
    s = f"{x:.2f}"
    whole, frac = s.split(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        whole = f"{head},{tail}"
    return ("-" if neg else "") + whole + "." + frac


def gstin(rng, state, typo=False):
    pan = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(5)) + f"{rng.randint(1000, 9999)}" + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
    first14 = f"{state}{pan}1Z"
    ok = first14 + gstin_checksum(first14)
    if not typo:
        return ok
    wrong = [c for c in "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ" if c != ok[-1]]
    return ok[:-1] + rng.choice(wrong)


def pool(dev: bool = False):
    """Held-out test entries; dev=True: entries outside the test set instead (for choosing prompts, never scored)."""
    t = pd.read_csv(ROOT / "data/processed/rate_table.csv", dtype=str).set_index("entry_id")
    ids = pd.read_csv(ROOT / "data/processed/test.csv").entry_id.unique()
    if dev:
        ids = sorted(set(t.index) - set(ids))
    rows = []
    for i in ids:
        if i not in t.index:
            continue
        e = t.loc[i]
        name = QUALIFIED.get(i) or short_name(e.description)
        m = re.search(r"\d{4}(?:\s?\d{2}){0,2}", str(e.hsn))
        hsn = m.group(0).replace(" ", "") if m else ""
        if (not hsn or len(name) < 4 or name.lower().startswith(("other", "all goods", "goods", "any ", "the following"))
                or str(e.gst_rate) in ("0.25", "1.5", "3.0")):
            continue
        rows.append(dict(entry_id=i, name=name, hsn=hsn[:8], rate=float(e.gst_rate),
                         prev=float(e.previous_gst_rate) if isinstance(e.previous_gst_rate, str) and e.previous_gst_rate else None))
    return rows


def wrong_rate(rng, item):
    if item["prev"] is not None and item["prev"] != item["rate"] and rng.random() < 0.6:
        return item["prev"], "rate before the 2026 change"
    old = [r for r in (12.0, 28.0) if r != item["rate"]]
    if rng.random() < 0.6:
        return rng.choice(old), "abolished slab"
    return rng.choice([s for s in SLABS if s != item["rate"]]), "wrong slab"


def make_bill(rng, items, k):
    (st, town), (bst, btown) = rng.sample(TOWNS, 2)
    inter = rng.random() < 0.35
    bst, btown = (bst, btown) if inter else (st, rng.choice(["", "East", "West", "Market Rd"]) and town)
    typo = rng.random() < 0.1
    d = date(2026, 11, 3) + timedelta(days=rng.randint(0, 44))
    lines = []
    for it in rng.sample(items, rng.randint(3, 6)):
        wrong = rng.random() < 0.3
        charged, kind = wrong_rate(rng, it) if wrong else (it["rate"], "")
        price = round(rng.choice([18, 45, 99, 120, 250, 480, 750, 1200, 2400, 5600]) * rng.uniform(0.8, 1.25), 2)
        qty = rng.choice([1, 2, 3, 4, 5, 6, 10] if price > 1000 else [1, 2, 3, 4, 5, 6, 10, 12, 20, 25, 50])
        taxable = round(qty * price, 2)
        tax = round(taxable * charged / 100, 2)
        lines.append(dict(entry_id=it["entry_id"], description=it["name"], hsn=it["hsn"] if rng.random() < 0.85 else "",
                          qty=qty, unit_price=price, taxable=taxable, charged_rate=charged, correct_rate=it["rate"],
                          wrong=wrong, kind=kind, tax=tax))
    taxable = round(sum(x["taxable"] for x in lines), 2)
    tax = round(sum(x["tax"] for x in lines), 2)
    return dict(id=f"bill_{k:03d}", seller=rng.choice(SELLERS), seller_town=town, seller_state=st,
                seller_gstin=gstin(rng, st, typo), gstin_typo=typo, buyer=rng.choice(BUYERS), buyer_town=btown,
                buyer_state=bst, buyer_gstin=gstin(rng, bst), invoice_no=f"{rng.choice(['INV', 'SB', 'TI', 'GST'])}/{rng.randint(25, 26)}-{rng.randint(100, 2999)}",
                date=d.isoformat(), inter_state=inter, lines=lines, taxable=taxable, tax=tax, total=round(taxable + tax, 2))


def F(path, size):
    return ImageFont.truetype(path, size)


def draw_a4(b):
    """Printed A4 tax invoice with a bordered table."""
    W, H = 1240, 1500
    im = Image.new("RGB", (W, H), "white")
    g = ImageDraw.Draw(im)
    g.rectangle([40, 40, W - 40, H - 40], outline="black", width=2)
    g.text((W // 2, 70), "TAX INVOICE", font=F(BOLD, 30), fill="black", anchor="mt")
    g.text((70, 120), b["seller"], font=F(BOLD, 34), fill="black")
    g.text((70, 165), f"{b['seller_town']}, {STATES[b['seller_state']]} ({b['seller_state']})", font=F(FONT, 22), fill="black")
    g.text((70, 197), f"GSTIN: {b['seller_gstin']}", font=F(BOLD, 24), fill="black")
    g.text((W - 70, 120), f"Invoice No: {b['invoice_no']}", font=F(FONT, 24), fill="black", anchor="ra")
    g.text((W - 70, 155), f"Date: {date.fromisoformat(b['date']).strftime('%d-%m-%Y')}", font=F(FONT, 24), fill="black", anchor="ra")
    g.line([40, 240, W - 40, 240], fill="black", width=2)
    g.text((70, 255), f"Bill to: {b['buyer']}, {b['buyer_town'] or b['seller_town']}", font=F(FONT, 22), fill="black")
    g.text((70, 287), f"GSTIN: {b['buyer_gstin']}   Place of supply: {STATES[b['buyer_state']]} ({b['buyer_state']})", font=F(FONT, 22), fill="black")
    cols = ["#", "Description of goods", "HSN", "Qty", "Rate", "Taxable", "GST%", "IGST" if b["inter_state"] else "CGST+SGST", "Amount"]
    xs = [(55, "la"), (92, "la"), (500, "la"), (640, "ra"), (760, "ra"), (885, "ra"), (955, "ra"), (1075, "ra"), (1188, "ra")]
    y = 340
    g.line([40, y - 8, W - 40, y - 8], fill="black", width=2)
    for (x, a), c in zip(xs, cols):
        g.text((x, y), c, font=F(BOLD, 17), fill="black", anchor=a)
    y += 36
    g.line([40, y - 6, W - 40, y - 6], fill="black", width=1)
    f = F(FONT, 20)
    for i, ln in enumerate(b["lines"], 1):
        vals = [str(i), ln["description"], ln["hsn"], str(ln["qty"]), inr(ln["unit_price"]), inr(ln["taxable"]),
                f"{ln['charged_rate']:g}%", inr(ln["tax"]), inr(ln["taxable"] + ln["tax"])]
        for (x, a), v in zip(xs, vals):
            g.text((x, y), v, font=f, fill="black", anchor=a)
        y += 40
    g.line([40, y + 4, W - 40, y + 4], fill="black", width=2)
    y += 24
    for label, v in (("Taxable value", b["taxable"]), ("Total GST", b["tax"]), ("Invoice total", b["total"])):
        g.text((W - 300, y), label, font=F(BOLD if label == "Invoice total" else FONT, 22), fill="black", anchor="ra")
        g.text((W - 70, y), inr(v), font=F(BOLD if label == "Invoice total" else FONT, 22), fill="black", anchor="ra")
        y += 34
    g.text((70, H - 110), "Goods once sold will not be taken back. Subject to local jurisdiction.", font=F(FONT, 18), fill="black")
    g.text((W - 70, H - 110), f"For {b['seller']}", font=F(FONT, 20), fill="black", anchor="ra")
    return im.crop((0, 0, W, min(H, y + 260)))


def draw_thermal(b):
    """Narrow thermal-printer receipt, monospaced."""
    W = 640
    lines = [b["seller"].upper(), f"{b['seller_town']}", f"GSTIN {b['seller_gstin']}", "TAX INVOICE", "-" * 42,
             f"Bill {b['invoice_no']}", f"Dt {date.fromisoformat(b['date']).strftime('%d/%m/%y')}",
             f"To {b['buyer']}", f"GSTIN {b['buyer_gstin']}", "-" * 42]
    for ln in b["lines"]:
        lines.append(ln["description"][:42])
        hs = f"HSN {ln['hsn']}" if ln["hsn"] else ""
        lines.append(f"  {ln['qty']} x {inr(ln['unit_price'])}  {hs}".rstrip())
        lines.append(f"  Taxable {inr(ln['taxable']):>12}  GST {ln['charged_rate']:g}%")
    lines += ["-" * 42, f"TAXABLE {inr(b['taxable']):>34}",
              (f"IGST {inr(b['tax']):>37}" if b["inter_state"] else f"CGST {inr(b['tax'] / 2):>37}"),
              *([] if b["inter_state"] else [f"SGST {inr(b['tax'] / 2):>37}"]), f"TOTAL {inr(b['total']):>36}", "-" * 42, "THANK YOU, VISIT AGAIN"]
    H = 60 + 30 * len(lines)
    im = Image.new("RGB", (W, H), (250, 248, 240))
    g = ImageDraw.Draw(im)
    f = F(MONO, 22)
    for i, t in enumerate(lines):
        bold = i < 4 or t.startswith("TOTAL")
        g.text((W // 2, 30 + 30 * i) if i < 4 or t.startswith("THANK") else (24, 30 + 30 * i), t,
               font=F(BOLD, 22) if bold and i < 4 else f, fill=(30, 30, 30), anchor="mt" if i < 4 or t.startswith("THANK") else "la")
    return im


def draw_plain(b):
    """Plain table from a billing app, serif font, CGST and SGST columns."""
    W = 1400
    rows = len(b["lines"])
    H = 520 + 44 * rows
    im = Image.new("RGB", (W, H), "white")
    g = ImageDraw.Draw(im)
    g.text((60, 50), b["seller"], font=F(SERIF, 36), fill=(20, 20, 60))
    g.text((60, 100), f"GSTIN {b['seller_gstin']} · {b['seller_town']}", font=F(SERIF, 22), fill=(60, 60, 60))
    g.text((W - 60, 50), f"Bill of supply / Tax invoice {b['invoice_no']}", font=F(SERIF, 22), fill="black", anchor="ra")
    g.text((W - 60, 84), date.fromisoformat(b["date"]).strftime("%d %b %Y"), font=F(SERIF, 22), fill="black", anchor="ra")
    g.text((60, 150), f"Customer: {b['buyer']} (GSTIN {b['buyer_gstin']})", font=F(SERIF, 22), fill="black")
    cols = ["Item", "HSN/SAC", "Qty", "Price", "Value", "Tax %", "CGST" if not b["inter_state"] else "IGST",
            "SGST" if not b["inter_state"] else "", "Total"]
    xs = [(60, "la"), (480, "la"), (640, "ra"), (770, "ra"), (900, "ra"), (980, "ra"), (1100, "ra"), (1220, "ra"), (1350, "ra")]
    y = 210
    g.rectangle([50, y - 10, W - 50, y + 30], fill=(235, 238, 245))
    for (x, a), c in zip(xs, cols):
        g.text((x, y), c, font=F(SERIF, 20), fill="black", anchor=a)
    y += 50
    for ln in b["lines"]:
        half = inr(ln["tax"] / 2)
        vals = [ln["description"], ln["hsn"] or "-", str(ln["qty"]), inr(ln["unit_price"]), inr(ln["taxable"]), f"{ln['charged_rate']:g}",
                half if not b["inter_state"] else inr(ln["tax"]), half if not b["inter_state"] else "", inr(ln["taxable"] + ln["tax"])]
        for (x, a), v in zip(xs, vals):
            g.text((x, y), v, font=F(SERIF, 20), fill="black", anchor=a)
        y += 44
    g.line([50, y, W - 50, y], fill=(150, 150, 150), width=1)
    g.text((W - 60, y + 20), f"Grand total  ₹ {inr(b['total'])}", font=F(SERIF, 26), fill="black", anchor="ra")
    return im


def photograph(im, rng):
    """Make a clean render look like a phone photo of paper."""
    pad = 60
    bg = Image.new("RGB", (im.width + 2 * pad, im.height + 2 * pad), tuple(rng.randint(90, 140) for _ in range(3)))
    bg.paste(im, (pad, pad))
    bg = bg.rotate(rng.uniform(-2.5, 2.5), resample=Image.BICUBIC, expand=False, fillcolor=bg.getpixel((0, 0)))
    bg = ImageEnhance.Brightness(bg).enhance(rng.uniform(0.85, 1.05))
    bg = ImageEnhance.Contrast(bg).enhance(rng.uniform(0.85, 1.1))
    bg = bg.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 1.0)))
    return bg


def main():
    args = [a for a in sys.argv[1:]]
    names = None
    if "--names" in args:
        i = args.index("--names")
        names = dict(pd.read_csv(args[i + 1])[["entry_id", "bill_name"]].values)
        del args[i:i + 2]
    dev = "--dev" in args
    args = [a for a in args if a != "--dev"]
    n, out = int(args[0]), Path(args[1])
    rng = random.Random(int(args[2]) if len(args) > 2 else 7)
    out.mkdir(parents=True, exist_ok=True)
    items = pool(dev)
    if names:
        items = [{**it, "name": names[it["entry_id"]]} for it in items if it["entry_id"] in names]
    for k in range(n):
        b = make_bill(rng, items, k)
        layout = ["a4", "thermal", "plain"][k % 3]
        b["layout"] = layout
        im = {"a4": draw_a4, "thermal": draw_thermal, "plain": draw_plain}[layout](b)
        photograph(im, rng).save(out / f"{b['id']}.jpg", quality=rng.randint(60, 85))
        (out / f"{b['id']}.json").write_text(json.dumps(b, indent=1))
    print(f"{n} bills from {len(items)} {'non-test' if dev else 'held-out'} entries -> {out}")


if __name__ == "__main__":
    main()
