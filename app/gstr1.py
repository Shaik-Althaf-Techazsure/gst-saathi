"""GSTR-1 (outward supplies) for a month, built from the workspace's issued invoices.

Tables: 4A B2B (registered buyers), 5 B2CL (unregistered, inter-state, invoice value above Rs 1 lakh, the limit
since 1 Aug 2024), 7 B2CS (all other unregistered sales, by place of supply and rate), 12 HSN summary (split into
B2B and B2C since 2025) and 13 documents issued. Drafts are left out; cancelled invoices only count in table 13.

The JSON follows the layout of the GST offline tool's import file; CSVs follow its Excel template's columns.
Check the file in the offline tool before filing.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from . import crm

router = APIRouter(prefix="/api/gstr1", tags=["gstr1"])
B2CL_LIMIT = Decimal("100000")
UQC = {"pcs": "PCS", "piece": "PCS", "pieces": "PCS", "nos": "NOS", "no": "NOS", "unit": "UNT", "units": "UNT",
       "kg": "KGS", "kgs": "KGS", "g": "GMS", "gm": "GMS", "gms": "GMS", "gram": "GMS", "ton": "TON", "tonne": "TON",
       "quintal": "QTL", "qtl": "QTL", "ltr": "LTR", "l": "LTR", "litre": "LTR", "liter": "LTR", "ml": "MLT",
       "mtr": "MTR", "m": "MTR", "metre": "MTR", "meter": "MTR", "sqm": "SQM", "sqft": "SQF", "bag": "BAG",
       "bags": "BAG", "box": "BOX", "btl": "BTL", "bottle": "BTL", "pkt": "PAC", "pack": "PAC", "packet": "PAC",
       "doz": "DOZ", "dozen": "DOZ", "set": "SET", "pair": "PRS", "prs": "PRS", "roll": "ROL", "can": "CAN",
       "bundle": "BDL", "carton": "CTN", "ctn": "CTN", "drum": "DRM", "tin": "TIN"}


def _d(x) -> Decimal:
    return Decimal(str(x or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _f(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def uqc(unit: str | None) -> str:
    return UQC.get(str(unit or "").strip().lower().rstrip("."), "OTH")


def _day(iso: str) -> str:
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b %Y')}"


def hsn_code(hsn: str | None) -> str | None:
    """The first HSN code in an entry's HSN text ("1211 90 13" -> 12119013, "1702 or 1704" -> 1702)."""
    m = re.match(r"\s*(\d[\d ]*)", str(hsn or ""))
    code = re.sub(r"\D", "", m.group(1)) if m else ""
    return code if len(code) >= 4 else None


def _period(period: str) -> tuple[str, str, str]:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", period or ""):
        raise HTTPException(422, "period must be YYYY-MM")
    y, m = period.split("-")
    label = dt.date(int(y), int(m), 1).strftime("%B %Y")
    return f"{period}-%", f"{m}{y}", label


def _pos(code: str | None) -> str:
    return f"{code}-{crm.STATES.get(code, '')}" if code else ""


def build(period: str) -> dict:
    like, fp, label = _period(period)
    b = crm.business()
    invs = crm.q(crm.INVOICE_SQL + " WHERE i.date LIKE ? ORDER BY i.date, i.id", (like,))
    items = defaultdict(list)
    for it in crm.q("SELECT ii.* FROM invoice_items ii JOIN invoices i ON i.id = ii.invoice_id WHERE i.date LIKE ? "
                    "ORDER BY ii.id", (like,)):
        items[it["invoice_id"]].append(it)
    b2b, b2cl, warnings = defaultdict(list), defaultdict(list), []
    b2cs = defaultdict(lambda: defaultdict(Decimal))
    hsn = {"b2b": defaultdict(lambda: defaultdict(Decimal)), "b2c": defaultdict(lambda: defaultdict(Decimal))}
    hsn_desc, missing_hsn = {}, []
    tot = defaultdict(Decimal)
    counts = defaultdict(int)
    drafts = 0
    for inv in invs:
        if inv["status"] == "draft":
            drafts += 1
            continue
        if inv["status"] == "cancelled":
            continue
        gstin = (inv.get("customer_gstin") or "").strip().upper()
        registered = bool(gstin) and crm.valid_gstin(gstin)
        if gstin and not registered:
            warnings.append({"kind": "gstin", "invoice_id": inv["id"],
                             "text": f"{inv['number']}: customer GSTIN {gstin} is not valid, so the invoice is reported as a sale to an unregistered buyer."})
        pos = inv.get("customer_state_code") or b["state_code"]
        by_rate = defaultdict(lambda: defaultdict(Decimal))
        for it in items[inv["id"]]:
            r = by_rate[float(it["rate"])]
            for k in ("taxable", "igst", "cgst", "sgst"):
                r[k] += _d(it[k])
            code = hsn_code(it.get("hsn"))
            if not code:
                missing_hsn.append(f"{inv['number']}: {it['description']}")
                continue
            key = (code, uqc(it.get("unit")), float(it["rate"]))
            h = hsn["b2b" if registered else "b2c"][key]
            h["qty"] += Decimal(str(it["qty"]))
            for k in ("taxable", "igst", "cgst", "sgst"):
                h[k] += _d(it[k])
            h["val"] += _d(it["total"])
            hsn_desc.setdefault(code, it["description"])
        value = _d(inv["total"])
        itms = [{"num": n, "itm_det": {"txval": _f(v["taxable"]), "rt": rt, "iamt": _f(v["igst"]), "camt": _f(v["cgst"]),
                                      "samt": _f(v["sgst"]), "csamt": 0}}
                for n, (rt, v) in enumerate(sorted(by_rate.items()), 1)]
        row = {"inum": inv["number"], "idt": dt.date.fromisoformat(inv["date"]).strftime("%d-%m-%Y"), "val": _f(value),
               "pos": pos, "itms": itms}
        if registered:
            section = "b2b"
            b2b[gstin].append({**row, "rchrg": "N", "inv_typ": "R", "_name": inv["customer_name"], "_id": inv["id"]})
        elif inv["supply"] == "inter" and value > B2CL_LIMIT:
            section = "b2cl"
            b2cl[pos].append({k: v for k, v in row.items() if k != "pos"} | {"_id": inv["id"]})
        else:
            section = "b2cs"
            for rt, v in by_rate.items():
                agg = b2cs[("INTER" if inv["supply"] == "inter" else "INTRA", pos, rt)]
                for k in ("taxable", "igst", "cgst", "sgst"):
                    agg[k] += v[k]
        counts[section] += 1
        for k in ("taxable", "igst", "cgst", "sgst"):
            tot[(section, k)] += sum((v[k] for v in by_rate.values()), Decimal(0))
        tot[(section, "value")] += value

    flags = [f for f in crm.all_flags() if f["date"].startswith(period)]
    for f in flags:
        warnings.append({"kind": "rate", "invoice_id": f["invoice_id"],
                         "text": f"{f['number']}: “{f['description']}” charged {f['charged']:g}% but the rate in force on "
                                 f"{_day(f['date'])} is {f['should_be']:g}% ({f['rule']})."})
    if missing_hsn:
        warnings.append({"kind": "hsn", "text": f"{len(missing_hsn)} line(s) have no usable HSN code and are left out of "
                                                f"the HSN summary: " + "; ".join(missing_hsn[:5]) + ("…" if len(missing_hsn) > 5 else "")})
    if drafts:
        warnings.append({"kind": "draft", "text": f"{drafts} draft invoice(s) dated {label} are not included. Issue or delete them."})

    # table 13: documents issued, per numbering series (prefix/FY/)
    series = defaultdict(list)
    for inv in invs:
        if inv["status"] != "draft":
            series[inv["number"].rsplit("/", 1)[0]].append(inv)
    docs = []
    for n, (stem, lst) in enumerate(sorted(series.items()), 1):
        nums = sorted(x["number"] for x in lst)
        cancel = sum(x["status"] == "cancelled" for x in lst)
        docs.append({"num": n, "from": nums[0], "to": nums[-1], "totnum": len(lst), "cancel": cancel,
                     "net_issue": len(lst) - cancel})

    def hsn_rows(kind):
        return [{"num": n, "hsn_sc": code, "desc": str(hsn_desc[code])[:30], "uqc": u, "qty": float(v["qty"]),
                 "rt": rt, "txval": _f(v["taxable"]), "iamt": _f(v["igst"]), "camt": _f(v["cgst"]), "samt": _f(v["sgst"]),
                 "csamt": 0, "val": _f(v["val"])}
                for n, ((code, u, rt), v) in enumerate(sorted(hsn[kind].items()), 1)]

    out = {
        "gstin": b.get("gstin") or "", "fp": fp,
        "b2b": [{"ctin": g, "inv": [{k: v for k, v in x.items() if not k.startswith("_")} for x in lst]}
                for g, lst in sorted(b2b.items())],
        "b2cl": [{"pos": p, "inv": [{k: v for k, v in x.items() if not k.startswith("_")} for x in lst]}
                 for p, lst in sorted(b2cl.items())],
        "b2cs": [{"sply_ty": t, "pos": p, "typ": "OE", "rt": rt, "txval": _f(v["taxable"]), "iamt": _f(v["igst"]),
                  "camt": _f(v["cgst"]), "samt": _f(v["sgst"]), "csamt": 0}
                 for (t, p, rt), v in sorted(b2cs.items())],
        "hsn": {"hsn_b2b": hsn_rows("b2b"), "hsn_b2c": hsn_rows("b2c")},
        "doc_issue": {"doc_det": [{"doc_num": 1, "docs": docs}]} if docs else {"doc_det": []},
    }
    summary = {s: {"count": counts[s], "value": _f(tot[(s, "value")]), "taxable": _f(tot[(s, "taxable")]),
                   "igst": _f(tot[(s, "igst")]), "cgst": _f(tot[(s, "cgst")]), "sgst": _f(tot[(s, "sgst")])}
               for s in ("b2b", "b2cl", "b2cs")}
    summary["total"] = {k: _f(sum((Decimal(str(summary[s][k])) for s in ("b2b", "b2cl", "b2cs")), Decimal(0)))
                        for k in ("value", "taxable", "igst", "cgst", "sgst")}
    summary["total"]["count"] = sum(counts.values())
    summary["total"]["tax"] = _f(sum((Decimal(str(summary["total"][k])) for k in ("igst", "cgst", "sgst")), Decimal(0)))
    names = {g: lst[0]["_name"] for g, lst in b2b.items()}
    return {"period": period, "label": label, "fp": fp, "gstin": out["gstin"], "summary": summary,
            "warnings": warnings, "json": out, "names": names, "b2cl_limit": float(B2CL_LIMIT), "states": crm.STATES}


@router.get("")
def gstr1(period: str = Query(..., description="YYYY-MM")):
    return build(period)


@router.get("/periods")
def periods():
    """Months that have invoices, newest first."""
    rows = crm.q("SELECT DISTINCT substr(date, 1, 7) AS p FROM invoices ORDER BY p DESC")
    return [r["p"] for r in rows]


@router.get("/download")
def download(period: str, fmt: str = Query("json", pattern="^(json|b2b|b2cl|b2cs|hsn_b2b|hsn_b2c|docs)$")):
    r = build(period)
    j = r["json"]
    name = f"GSTR1_{r['gstin'] or 'NOGSTIN'}_{r['fp']}"
    if fmt == "json":
        import json
        return Response(json.dumps(j, indent=1), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    day = lambda s: dt.datetime.strptime(s, "%d-%m-%Y").strftime("%d-%b-%Y")  # noqa: E731
    buf = io.StringIO()
    w = csv.writer(buf)
    if fmt == "b2b":
        w.writerow(["GSTIN/UIN of Recipient", "Receiver Name", "Invoice Number", "Invoice date", "Invoice Value",
                    "Place Of Supply", "Reverse Charge", "Applicable % of Tax Rate", "Invoice Type", "E-Commerce GSTIN",
                    "Rate", "Taxable Value", "Cess Amount"])
        for g in j["b2b"]:
            for inv in g["inv"]:
                for it in inv["itms"]:
                    w.writerow([g["ctin"], r["names"].get(g["ctin"], ""), inv["inum"], day(inv["idt"]), inv["val"],
                                _pos(inv["pos"]), "N", "", "Regular B2B", "", it["itm_det"]["rt"], it["itm_det"]["txval"], 0])
    elif fmt == "b2cl":
        w.writerow(["Invoice Number", "Invoice date", "Invoice Value", "Place Of Supply", "Applicable % of Tax Rate",
                    "Rate", "Taxable Value", "Cess Amount", "E-Commerce GSTIN"])
        for p in j["b2cl"]:
            for inv in p["inv"]:
                for it in inv["itms"]:
                    w.writerow([inv["inum"], day(inv["idt"]), inv["val"], _pos(p["pos"]), "", it["itm_det"]["rt"],
                                it["itm_det"]["txval"], 0, ""])
    elif fmt == "b2cs":
        w.writerow(["Type", "Place Of Supply", "Applicable % of Tax Rate", "Rate", "Taxable Value", "Cess Amount",
                    "E-Commerce GSTIN"])
        for x in j["b2cs"]:
            w.writerow(["OE", _pos(x["pos"]), "", x["rt"], x["txval"], 0, ""])
    elif fmt in ("hsn_b2b", "hsn_b2c"):
        w.writerow(["HSN", "Description", "UQC", "Total Quantity", "Total Value", "Rate", "Taxable Value",
                    "Integrated Tax Amount", "Central Tax Amount", "State/UT Tax Amount", "Cess Amount"])
        for x in j["hsn"][fmt]:
            w.writerow([x["hsn_sc"], x["desc"], x["uqc"], x["qty"], x["val"], x["rt"], x["txval"], x["iamt"], x["camt"],
                        x["samt"], 0])
    else:
        w.writerow(["Nature of Document", "Sr. No. From", "Sr. No. To", "Total Number", "Cancelled"])
        for d in (j["doc_issue"]["doc_det"][0]["docs"] if j["doc_issue"]["doc_det"] else []):
            w.writerow(["Invoices for outward supply", d["from"], d["to"], d["totnum"], d["cancel"]])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}_{fmt}.csv"'})
