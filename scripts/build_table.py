"""Build the current GST goods rate table (as of 17 Dec 2026) from the published
notification text: 9/2025 (rates) and 10/2025 (exemptions), then apply the
amendments 19/2025, 01/2026, 02/2026 and 03/2026.

Run: .venv/bin/python -I scripts/build_table.py data/raw/taxguru data/processed
"""
import re
import sys
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

RAW, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

# Schedule -> central tax (CGST) rate, from the operative paragraph of 9/2025.
SCHEDULE_CGST = {"I": 2.5, "II": 9, "III": 20, "IV": 1.5, "V": 0.125, "VI": 0.75, "VII": 14}
SNO_RE = re.compile(r"^\s*(\d+\s*[A-Z]?)\s*\.?\s*$")
HSN_TOKEN = re.compile(r"^[\d\s,()]+$|^(Chapter|Any Chapter|\d{2,8})", re.I)


def clean(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("\xa0", " ")).strip()


def article(path: Path):
    s = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "lxml")
    return s.select_one(".entry-content") or s.select_one("article")


def parse_rows(table):
    """Yield (sno, hsn, description) from a schedule table; rows without a
    serial number are continuation text and get appended to the previous row."""
    out = []
    for tr in table.find_all("tr"):
        cells = [clean(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
        cells = [c for c in cells]
        if not any(cells):
            continue
        m = SNO_RE.match(cells[0]) if cells else None
        if not m:
            if out and len(" ".join(cells)) > 3 and not re.match(r"^\(?\d\)?$", cells[0] or "x"):
                extra = " ".join(c for c in cells if c)
                if not extra.startswith("S. No") and extra not in ("(1) (2) (3)",):
                    out[-1][2] += " " + extra
            continue
        sno = m.group(1).replace(" ", "")
        rest = [c for c in cells[1:] if c]
        if not rest:
            continue
        # description = last non-empty cell; HSN = the cells before it
        desc = rest[-1]
        hsn = " ".join(rest[:-1])
        if not hsn and re.match(r"^[\d ,]+", desc):  # merged cell like "0402 Milk ..."
            mm = re.match(r"^([\d ,]+)\s+(.*)$", desc)
            if mm:
                hsn, desc = mm.group(1), mm.group(2)
        out.append([sno, clean(hsn), clean(desc)])
    return out


rows = []

# ---- 9/2025 rate schedules -------------------------------------------------
art = article(RAW / "n09_2025_goods_rates.html")
current = None
for tb in art.find_all("table"):
    head = tb.find_previous(string=re.compile(r"Schedule\s+[IVX]+\s*[–-]", re.I))
    m = re.search(r"Schedule\s+([IVX]+)\s*[–-]", str(head or ""))
    if m and m.group(1) in SCHEDULE_CGST:
        current = m.group(1)
    first = clean(tb.find("tr").get_text(" ")) if tb.find("tr") else ""
    if first.startswith("M T W"):  # calendar widget
        continue
    for sno, hsn, desc in parse_rows(tb):
        rows.append(dict(schedule=current, sno=sno, hsn=hsn, description=desc,
                         cgst_rate=SCHEDULE_CGST[current], source="9/2025-Central Tax (Rate)",
                         effective_from="2025-09-22", amended_by="", previous_gst_rate=None,
                         change_note=""))

# ---- 10/2025 exemptions (nil rate) ----------------------------------------
art = article(RAW / "n10_2025_goods_exemptions.html")
k = 0
for tb in art.find_all("table"):
    first = clean(tb.find("tr").get_text(" ")) if tb.find("tr") else ""
    if first.startswith("M T W"):
        continue
    # first table is the exemption Schedule; later tables are annexure lists
    # (e.g. specified life-saving drugs, handmade musical instruments)
    label = "EXEMPT" if k == 0 else f"EXEMPT_LIST{k}"
    k += 1
    for sno, hsn, desc in parse_rows(tb):
        rows.append(dict(schedule=label, sno=sno, hsn=hsn, description=desc, cgst_rate=0.0,
                         source="10/2025-Central Tax (Rate)", effective_from="2025-09-22",
                         amended_by="", previous_gst_rate=None, change_note=""))

df = pd.DataFrame(rows)


def find(schedule, sno):
    idx = df.index[(df.schedule == schedule) & (df.sno == sno)]
    assert len(idx) == 1, (schedule, sno, len(idx))
    return idx[0]


def add(schedule, sno, hsn, desc, source, eff, prev=None, note=""):
    global df
    df = pd.concat([df, pd.DataFrame([dict(
        schedule=schedule, sno=sno, hsn=hsn, description=desc,
        cgst_rate=SCHEDULE_CGST.get(schedule, 0.0), source=source, effective_from=eff,
        amended_by=source, previous_gst_rate=prev, change_note=note)])], ignore_index=True)


# ---- 19/2025: tobacco restructure, w.e.f. 1 Feb 2026 -----------------------
N19, E19 = "19/2025-Central Tax (Rate)", "2026-02-01"
df = df[df.schedule != "VII"].reset_index(drop=True)  # Schedule VII (14%) omitted
add("II", "4A", "2403 19 21, 2403 19 29", "Biris", N19, E19, 28, "Biris moved from 28% to 18% from 1 Feb 2026")
for sno, hsn, desc in [
    ("14", "2106 90 20", "Pan masala"),
    ("15", "2401", "Unmanufactured tobacco; tobacco refuse [other than tobacco leaves]"),
    ("16", "2402", "Cigars, cheroots, cigarillos and cigarettes, of tobacco or of tobacco substitutes"),
    ("17", "2403 (other than 2403 19 21, 2403 19 29)", "Other manufactured tobacco and manufactured tobacco substitutes; homogenised or reconstituted tobacco; tobacco extracts and essences [other than biris]"),
    ("18", "2404 11 00", "Products containing tobacco or reconstituted tobacco and intended for inhalation without combustion"),
    ("19", "2404 19 00", "Products containing tobacco or nicotine substitutes and intended for inhalation without combustion"),
]:
    add("III", sno, hsn, desc, N19, E19, 28, "Moved from 28% (Schedule VII) to 40% from 1 Feb 2026")

# ---- 01/2026: tariff entries aligned with Finance Act 2026, w.e.f. 1 May 2026
N01, E01 = "01/2026-Central Tax (Rate)", "2026-05-01"
for sched, sno, hsn in [("I", "150", "2202 99 21, 2202 99 29"), ("I", "151", "2202 99 31, 2202 99 39"),
                        ("III", "2", "2202 91 00, 2202 99 91, 2202 99 99"), ("III", "3", "2202 99 91, 2202 99 99")]:
    i = find(sched, sno)
    df.loc[i, ["hsn", "amended_by"]] = [hsn, N01]
    df.loc[i, "change_note"] = "Tariff code updated from 1 May 2026 (rate unchanged)"

# ---- 02/2026: fertilisers + retreaded tractor tyres, w.e.f. 1 Nov 2026 ------
N02, E02 = "02/2026-Central Tax (Rate)", "2026-11-01"
i = find("I", "237")
df.loc[i, ["description", "amended_by", "change_note"]] = [
    "All goods i.e. animal or vegetable fertilisers or organic fertilisers pre-packaged and labelled. "
    "Explanation.- This entry includes sea-weed extract based bio-stimulants, as registered under Schedule VI "
    "to the Fertiliser (Inorganic, Organic or Mixed) (Control) Order, 1985.",
    N02, "Seaweed-extract bio-stimulants expressly covered from 1 Nov 2026"]
add("I", "272A", "4012", "Retreaded tractor tyres", N02, E02, 18, "Moved from 18% to 5% from 1 Nov 2026")
i = find("II", "138")
df.loc[i, ["description", "amended_by", "change_note"]] = [
    "Retreaded or used pneumatic tyres of rubber (other than retreaded tractor tyres); solid or cushion tyres, "
    "tyre treads and tyre flaps, of rubber", N02, "Retreaded tractor tyres carved out to 5% from 1 Nov 2026"]

# ---- 03/2026: psyllium seeds exempted, w.e.f. 1 Nov 2026 --------------------
add("EXEMPT", "87A", "1211 90 13", "Psyllium seeds (Isobgul/Isobgol)", "03/2026-Central Tax (Rate)",
    "2026-11-01", None, "Exempted (nil GST) from 1 Nov 2026")

# ---- derived columns ---------------------------------------------------------
df["gst_rate"] = df.cgst_rate * 2
df["sgst_rate"] = df.cgst_rate
df["igst_rate"] = df.gst_rate
df["entry_id"] = df.source.str.split("-").str[0] + "/" + df.schedule + "/" + df.sno
df = df[["entry_id", "schedule", "sno", "hsn", "description", "gst_rate", "cgst_rate", "sgst_rate",
         "igst_rate", "source", "effective_from", "amended_by", "previous_gst_rate", "change_note"]]
df.to_csv(OUT / "rate_table.csv", index=False)

print(df.groupby(["schedule", "gst_rate"]).size().to_string())
print("total entries:", len(df))
print("duplicate (schedule, sno):", df.duplicated(["schedule", "sno"]).sum())
print("empty hsn:", (df.hsn == "").sum(), "| short desc (<4 chars):", (df.description.str.len() < 4).sum())
