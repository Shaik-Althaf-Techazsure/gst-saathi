"""Business workspace: customers, a product catalog mapped to official GST entries, GST invoices,
compliance checks and an activity log. Stored in SQLite (DATA_DIR/saathi.db).

Compliance engine:
- a product's saved rate is compared with the rate of its official entry today ("catalog check");
- every invoice line is compared with the rate in force on the invoice date ("invoice audit").
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
import threading
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from .rates import ROOT, fmt_rate, table

DB_PATH = Path(os.getenv("DATA_DIR", ROOT / "data/app")) / "saathi.db"
STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura",
    "17": "Meghalaya", "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh",
    "23": "Madhya Pradesh", "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra",
    "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory"}
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
router = APIRouter(prefix="/api")

SCHEMA = """
CREATE TABLE IF NOT EXISTS business (id INTEGER PRIMARY KEY CHECK (id = 1), name TEXT NOT NULL, gstin TEXT,
  state_code TEXT NOT NULL, address TEXT, phone TEXT, email TEXT, invoice_prefix TEXT NOT NULL DEFAULT 'INV',
  demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, gstin TEXT, state_code TEXT,
  phone TEXT, email TEXT, address TEXT, notes TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, sku TEXT, unit TEXT DEFAULT 'pcs',
  price REAL NOT NULL DEFAULT 0, entry_id TEXT, hsn TEXT, saved_rate REAL, rate_saved_on TEXT, notes TEXT,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoices (id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, customer_id INTEGER
  REFERENCES customers(id), date TEXT NOT NULL, status TEXT NOT NULL, supply TEXT NOT NULL, notes TEXT,
  taxable REAL, cgst REAL, sgst REAL, igst REAL, total REAL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoice_items (id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES
  invoices(id) ON DELETE CASCADE, product_id INTEGER, entry_id TEXT, description TEXT NOT NULL, hsn TEXT,
  qty REAL NOT NULL, unit TEXT, price REAL NOT NULL, rate REAL NOT NULL, taxable REAL, cgst REAL, sgst REAL,
  igst REAL, total REAL);
CREATE TABLE IF NOT EXISTS activity (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, question TEXT, rate REAL,
  status TEXT, entry_id TEXT, answer TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, question TEXT NOT NULL, answer TEXT, status TEXT,
  shown_entry_id TEXT, verdict TEXT NOT NULL, correct_entry_id TEXT, comment TEXT, created_at TEXT NOT NULL);
"""


# ---------------------------------------------------------------- helpers
def gstin_checksum(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        v = _ALNUM.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _ALNUM[(36 - total % 36) % 36]


def valid_gstin(g: str) -> bool:
    return bool(GSTIN_RE.match(g)) and g[:2] in STATES and gstin_checksum(g[:14]) == g[14]


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def db() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA foreign_keys = ON")
            _conn.execute("PRAGMA journal_mode = WAL")
            _conn.executescript(SCHEMA)
            if os.getenv("DEMO_DATA", "1") == "1" and not _conn.execute("SELECT 1 FROM business").fetchone():
                seed_demo(_conn)
        return _conn


def q(sql: str, args=()) -> list[dict]:
    with _lock:
        return [dict(r) for r in db().execute(sql, args).fetchall()]


def q1(sql: str, args=()) -> dict | None:
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql: str, args=()) -> int:
    with _lock:
        c = db().execute(sql, args)
        db().commit()
        return c.lastrowid


def business() -> dict:
    b = q1("SELECT * FROM business WHERE id = 1")
    if not b:
        raise HTTPException(409, "Set up your business first")
    b["state"] = STATES.get(b["state_code"], "")
    return b


def rate_on(entry: dict, date: str) -> tuple[float, bool]:
    """GST rate of an official entry on a given date. Returns (rate, known)."""
    if date < entry["effective_from"]:
        prev = table().t.loc[table().t.entry_id == entry["entry_id"], "previous_gst_rate"]
        if len(prev) and str(prev.iloc[0]).strip():
            return float(prev.iloc[0]), True
        return float(entry["gst_rate"]), False
    return float(entry["gst_rate"]), True


def entry_brief(e: dict | None) -> dict | None:
    if not e:
        return None
    keys = ("entry_id", "hsn", "description", "gst_rate", "cgst_rate", "sgst_rate", "igst_rate", "source",
            "schedule_label", "sno", "effective_from", "effective_label", "change_note", "changed", "rate_label")
    return {k: e[k] for k in keys}


# ---------------------------------------------------------------- business
class BusinessIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    gstin: str | None = Field(None, max_length=15)
    state_code: str = Field(..., min_length=2, max_length=2)
    address: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=120)
    invoice_prefix: str = Field("INV", min_length=1, max_length=10, pattern=r"^[A-Za-z0-9-]+$")

    @field_validator("gstin")
    @classmethod
    def _g(cls, v):
        v = (v or "").strip().upper() or None
        if v and not valid_gstin(v):
            raise ValueError("Not a valid GSTIN (format or check digit)")
        return v

    @field_validator("state_code")
    @classmethod
    def _s(cls, v):
        if v not in STATES:
            raise ValueError("Unknown state code")
        return v


@router.get("/business")
def get_business():
    return {**business(), "states": STATES}


@router.put("/business")
def put_business(b: BusinessIn):
    if b.gstin and b.gstin[:2] != b.state_code:
        raise HTTPException(422, "GSTIN state code does not match the state")
    ex("""INSERT INTO business (id, name, gstin, state_code, address, phone, email, invoice_prefix, demo)
          VALUES (1, ?, ?, ?, ?, ?, ?, ?, 0) ON CONFLICT(id) DO UPDATE SET name=excluded.name, gstin=excluded.gstin,
          state_code=excluded.state_code, address=excluded.address, phone=excluded.phone, email=excluded.email,
          invoice_prefix=excluded.invoice_prefix""",
       (b.name, b.gstin, b.state_code, b.address, b.phone, b.email, b.invoice_prefix))
    return get_business()


@router.get("/gstin/{gstin}")
def check_gstin(gstin: str):
    g = gstin.strip().upper()
    ok = valid_gstin(g)
    return {"gstin": g, "valid": ok, "state_code": g[:2] if ok else None, "state": STATES.get(g[:2]) if ok else None,
            "pan": g[2:12] if ok else None}


# ---------------------------------------------------------------- customers
class CustomerIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    gstin: str | None = Field(None, max_length=15)
    state_code: str | None = None
    phone: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=120)
    address: str | None = Field(None, max_length=300)
    notes: str | None = Field(None, max_length=1000)

    @field_validator("gstin")
    @classmethod
    def _g(cls, v):
        v = (v or "").strip().upper() or None
        if v and not valid_gstin(v):
            raise ValueError("Not a valid GSTIN (format or check digit)")
        return v


def _customer_out(c: dict) -> dict:
    c["state"] = STATES.get(c.get("state_code") or "", "")
    c["type"] = "B2B" if c.get("gstin") else "B2C"
    return c


CUSTOMER_SQL = """SELECT c.*, COUNT(i.id) AS invoices, COALESCE(SUM(CASE WHEN i.status != 'cancelled' THEN i.total END), 0)
  AS billed, COALESCE(SUM(CASE WHEN i.status = 'issued' THEN i.total END), 0) AS outstanding, MAX(i.date) AS last_invoice
  FROM customers c LEFT JOIN invoices i ON i.customer_id = c.id AND i.status != 'draft'"""


@router.get("/customers")
def list_customers(search: str = ""):
    s = f"%{search.strip()}%"
    rows = q(CUSTOMER_SQL + " WHERE c.name LIKE ? OR IFNULL(c.gstin,'') LIKE ? OR IFNULL(c.phone,'') LIKE ? "
             "GROUP BY c.id ORDER BY billed DESC, c.name", (s, s, s))
    return [_customer_out(r) for r in rows]


@router.get("/customers/{cid}")
def get_customer(cid: int):
    c = q1(CUSTOMER_SQL + " WHERE c.id = ? GROUP BY c.id", (cid,))
    if not c:
        raise HTTPException(404, "Customer not found")
    c = _customer_out(c)
    c["invoice_list"] = q("SELECT id, number, date, status, total FROM invoices WHERE customer_id = ? ORDER BY date DESC",
                          (cid,))
    return c


def _customer_state(c: CustomerIn) -> str | None:
    st = c.gstin[:2] if c.gstin else c.state_code
    if st and st not in STATES:
        raise HTTPException(422, "Unknown state code")
    return st


@router.post("/customers", status_code=201)
def create_customer(c: CustomerIn):
    cid = ex("INSERT INTO customers (name, gstin, state_code, phone, email, address, notes, created_at) "
             "VALUES (?,?,?,?,?,?,?,?)", (c.name, c.gstin, _customer_state(c), c.phone, c.email, c.address, c.notes,
                                          _now()))
    return get_customer(cid)


@router.put("/customers/{cid}")
def update_customer(cid: int, c: CustomerIn):
    get_customer(cid)
    ex("UPDATE customers SET name=?, gstin=?, state_code=?, phone=?, email=?, address=?, notes=? WHERE id=?",
       (c.name, c.gstin, _customer_state(c), c.phone, c.email, c.address, c.notes, cid))
    return get_customer(cid)


@router.delete("/customers/{cid}", status_code=204)
def delete_customer(cid: int):
    if q1("SELECT 1 FROM invoices WHERE customer_id = ?", (cid,)):
        raise HTTPException(409, "This customer has invoices; it can't be deleted")
    ex("DELETE FROM customers WHERE id = ?", (cid,))


# ---------------------------------------------------------------- products
class ProductIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    sku: str | None = Field(None, max_length=40)
    unit: str = Field("pcs", max_length=12)
    price: float = Field(0, ge=0, le=1e9)
    entry_id: str | None = Field(None, max_length=40)
    notes: str | None = Field(None, max_length=1000)


def _product_out(p: dict) -> dict:
    e = table().get(p["entry_id"]) if p.get("entry_id") else None
    p["official"] = entry_brief(e)
    if not e:
        p["compliance"] = "unmapped"
    elif p.get("saved_rate") is not None and float(p["saved_rate"]) != float(e["gst_rate"]):
        p["compliance"] = "rate_changed"
    else:
        p["compliance"] = "ok"
    p["current_rate"] = float(e["gst_rate"]) if e else p.get("saved_rate")
    return p


@router.get("/products")
def list_products(search: str = "", compliance: str | None = None):
    s = f"%{search.strip()}%"
    rows = [_product_out(r) for r in q("SELECT * FROM products WHERE name LIKE ? OR IFNULL(sku,'') LIKE ? OR "
                                       "IFNULL(hsn,'') LIKE ? ORDER BY name", (s, s, s))]
    return [r for r in rows if not compliance or r["compliance"] == compliance]


@router.get("/products/{pid}")
def get_product(pid: int):
    p = q1("SELECT * FROM products WHERE id = ?", (pid,))
    if not p:
        raise HTTPException(404, "Product not found")
    p = _product_out(p)
    p["sold"] = q1("SELECT COALESCE(SUM(ii.qty),0) AS qty, COALESCE(SUM(ii.taxable),0) AS taxable FROM invoice_items ii "
                   "JOIN invoices i ON i.id = ii.invoice_id WHERE ii.product_id = ? AND i.status IN ('issued','paid')",
                   (pid,))
    return p


def _entry_or_422(entry_id: str | None) -> dict | None:
    if not entry_id:
        return None
    e = table().get(entry_id)
    if not e:
        raise HTTPException(422, "Unknown official entry")
    return e


@router.post("/products", status_code=201)
def create_product(p: ProductIn):
    e = _entry_or_422(p.entry_id)
    pid = ex("INSERT INTO products (name, sku, unit, price, entry_id, hsn, saved_rate, rate_saved_on, notes, created_at) "
             "VALUES (?,?,?,?,?,?,?,?,?,?)",
             (p.name, p.sku, p.unit, p.price, p.entry_id, e["hsn"] if e else None,
              float(e["gst_rate"]) if e else None, dt.date.today().isoformat(), p.notes, _now()))
    return get_product(pid)


@router.put("/products/{pid}")
def update_product(pid: int, p: ProductIn):
    old = get_product(pid)
    e = _entry_or_422(p.entry_id)
    remapped = p.entry_id != old["entry_id"]
    ex("UPDATE products SET name=?, sku=?, unit=?, price=?, entry_id=?, hsn=?, saved_rate=?, rate_saved_on=?, notes=? "
       "WHERE id=?", (p.name, p.sku, p.unit, p.price, p.entry_id, e["hsn"] if e else None,
                      (float(e["gst_rate"]) if e else None) if remapped else old["saved_rate"],
                      dt.date.today().isoformat() if remapped else old["rate_saved_on"], p.notes, pid))
    return get_product(pid)


@router.post("/products/{pid}/sync")
def sync_product(pid: int):
    p = get_product(pid)
    if not p["official"]:
        raise HTTPException(409, "Map this product to an official entry first")
    ex("UPDATE products SET saved_rate=?, hsn=?, rate_saved_on=? WHERE id=?",
       (float(p["official"]["gst_rate"]), p["official"]["hsn"], dt.date.today().isoformat(), pid))
    return get_product(pid)


@router.delete("/products/{pid}", status_code=204)
def delete_product(pid: int):
    ex("DELETE FROM products WHERE id = ?", (pid,))


# ---------------------------------------------------------------- bulk import (item list from Tally, Excel, ...)
class ImportRow(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    hsn: str | None = Field(None, max_length=16)
    rate: float | None = Field(None, ge=0, le=40)  # GST % the item carries in the trader's current software
    price: float | None = Field(None, ge=0, le=1e9)
    unit: str | None = Field(None, max_length=12)
    sku: str | None = Field(None, max_length=40)


class ImportCheckIn(BaseModel):
    rows: list[ImportRow] = Field(..., min_length=1, max_length=500)


def _digits(x) -> str:
    return re.sub(r"\D", "", str(x or ""))


TRADE_NAMES = {  # everyday names in item lists -> words the official descriptions use
    "ac": "air conditioning machines", "kaju": "cashew nuts", "badam": "almonds", "kishmish": "raisins grapes dried",
    "isabgol": "psyllium isobgol", "atta": "wheat flour", "maida": "wheat flour", "besan": "gram flour",
    "chawal": "rice", "cheeni": "sugar", "namak": "salt", "sabun": "soap", "dal": "dried leguminous vegetables pulses",
    "bulb": "lamps", "led": "lamps", "tv": "television", "fridge": "refrigerators", "mobile": "mobile telephones",
    "cycle": "bicycles", "pen": "pens", "copy": "exercise book notebook", "chappal": "footwear", "tyre": "tyres",
}


def match_item(name: str, hsn: str | None = None, k: int = 4) -> tuple[list[dict], bool]:
    """Official entries for an item name, best first. An HSN that comes with the item (4+ digits) decides the
    heading, the name decides within it. Returns (candidates, hsn_agrees)."""
    T = table()
    words = [w for w in re.findall(r"[^\W_]+(?:[-.][^\W_]+)*", name.lower()) if not re.search(r"\d", w)]
    query = " ".join(words + [TRADE_NAMES[w] for w in words if w in TRADE_NAMES])
    sc = T.scores(query) if query else [0.0] * T.n
    code = _digits(hsn)
    pool = sorted(range(T.n), key=lambda i: -sc[i])[:12]
    under = []
    if len(code) >= 4:
        under = list(T.t.index[T.t.hsn_digits.str.contains(code[:4], regex=False)])
        pool = list(dict.fromkeys(pool + sorted(under, key=lambda i: -sc[i])[:12]))
    top = max((sc[i] for i in pool), default=0) or 1.0
    qset = set(query.split())

    def excluded(i):  # every query word the entry shares appears only in an "other than ..." clause
        d = str(T.t.description.iloc[i]).lower()
        outside = re.sub(r"other than[^,;.)]*", " ", d)
        shared = [w for w in qset if len(w) > 3 and w in d]
        return bool(shared) and not any(w in outside for w in shared)

    def rank(i):
        s = sc[i] / top - (0.8 if excluded(i) else 0)
        if len(code) >= 4:
            hd = str(T.t.hsn_digits.iloc[i])
            if code[:4] in hd:
                s += 1.1 + (0.3 if len(code) >= 6 and code[:6] in hd else 0)
        return s

    best = sorted((i for i in pool if sc[i] > 0 or i in under), key=lambda i: -rank(i))[:k]
    if not best:
        return [], False
    cands = [T.record(int(i), round(rank(i), 2)) for i in best]
    agrees = len(code) >= 4 and code[:4] in _digits(cands[0]["hsn"])
    return cands, agrees


@router.post("/products/import/check")
def import_check(body: ImportCheckIn):
    existing = {r["name"].strip().lower() for r in q("SELECT name FROM products")}
    out = []
    for n, r in enumerate(body.rows):
        cands, agrees = match_item(r.name, r.hsn)
        e = cands[0] if cands else None
        if not e:
            status = "no_match"
        elif r.rate is not None and abs(float(r.rate) - float(e["gst_rate"])) > 1e-9:
            status = "rate_wrong"
        elif _digits(r.hsn) and len(_digits(r.hsn)) >= 4 and not agrees:
            status = "check_hsn"
        elif not _digits(r.hsn) and r.rate is None:
            status = "suggested"
        else:
            status = "ok"
        out.append({"row": n, **r.model_dump(), "status": status, "hsn_agrees": agrees,
                    "exists": r.name.strip().lower() in existing, "candidates": cands})
    counts = {s: sum(1 for x in out if x["status"] == s) for s in ("ok", "suggested", "rate_wrong", "check_hsn", "no_match")}
    return {"rows": out, "counts": counts, "as_of": dt.date.today().isoformat()}


class ImportIn(BaseModel):
    rows: list[ProductIn] = Field(..., min_length=1, max_length=500)


@router.post("/products/import", status_code=201)
def import_products(body: ImportIn):
    existing = {r["name"].strip().lower() for r in q("SELECT name FROM products")}
    added, skipped = [], []
    with _lock:
        for p in body.rows:
            if p.name.strip().lower() in existing:
                skipped.append(p.name)
                continue
            added.append(create_product(p)["id"])
            existing.add(p.name.strip().lower())
    return {"added": len(added), "skipped": skipped}


# ---------------------------------------------------------------- invoices
class ItemIn(BaseModel):
    product_id: int | None = None
    description: str | None = Field(None, max_length=300)
    qty: float = Field(..., gt=0, le=1e7)
    price: float = Field(..., ge=0, le=1e9)
    rate: float | None = Field(None, ge=0, le=100)


class InvoiceIn(BaseModel):
    customer_id: int
    date: dt.date
    status: Literal["draft", "issued", "paid"] = "issued"
    notes: str | None = Field(None, max_length=1000)
    items: list[ItemIn] = Field(..., min_length=1, max_length=200)


class StatusIn(BaseModel):
    status: Literal["draft", "issued", "paid", "cancelled"]


def _next_number(prefix: str, date: str) -> str:
    fy = int(date[:4]) if date[5:7] >= "04" else int(date[:4]) - 1
    stem = f"{prefix}/{fy}-{str(fy + 1)[2:]}/"
    last = q1("SELECT number FROM invoices WHERE number LIKE ? ORDER BY id DESC LIMIT 1", (stem + "%",))
    n = int(last["number"].rsplit("/", 1)[1]) + 1 if last else 1
    return f"{stem}{n:04d}"


def _build_lines(inv: InvoiceIn, supply: str) -> tuple[list[dict], dict]:
    date = inv.date.isoformat()
    lines, tot = [], {k: Decimal(0) for k in ("taxable", "cgst", "sgst", "igst", "total")}
    for it in inv.items:
        prod = get_product(it.product_id) if it.product_id else None
        entry = table().get(prod["entry_id"]) if prod and prod.get("entry_id") else None
        rate = it.rate if it.rate is not None else (rate_on(entry, date)[0] if entry else (prod or {}).get("saved_rate"))
        if rate is None:
            raise HTTPException(422, f"Set a GST rate for “{it.description or (prod or {}).get('name')}”")
        desc = (it.description or (prod or {}).get("name") or "").strip()
        if not desc:
            raise HTTPException(422, "Each line needs a product or a description")
        taxable = _money(Decimal(str(it.qty)) * Decimal(str(it.price)))
        tax = _money(taxable * Decimal(str(rate)) / 100)
        cgst = sgst = igst = Decimal(0)
        if supply == "inter":
            igst = tax
        else:
            cgst = _money(tax / 2)
            sgst = tax - cgst
        line = dict(product_id=it.product_id, entry_id=entry["entry_id"] if entry else None, description=desc,
                    hsn=(entry or {}).get("hsn") or (prod or {}).get("hsn") or "", qty=it.qty,
                    unit=(prod or {}).get("unit") or "pcs", price=it.price, rate=float(rate), taxable=taxable,
                    cgst=cgst, sgst=sgst, igst=igst, total=taxable + tax)
        lines.append(line)
        for k in tot:
            tot[k] += line[k]
    return lines, tot


def _audit(inv: dict, items: list[dict]) -> list[dict]:
    """Lines whose rate differs from the rate in force on the invoice date."""
    flags = []
    if inv["status"] in ("draft", "cancelled"):
        return flags
    for it in items:
        e = table().get(it["entry_id"]) if it.get("entry_id") else None
        if not e:
            continue
        should, known = rate_on(e, inv["date"])
        if known and abs(float(it["rate"]) - should) > 1e-9:
            flags.append({"invoice_id": inv["id"], "number": inv["number"], "date": inv["date"],
                          "description": it["description"], "charged": float(it["rate"]), "should_be": should,
                          "rule": f"{e['schedule_label']}, S. No. {e['sno']}, Notification {e.get('amended_by') or e['source']}",
                          "effective": e["effective_label"],
                          "tax_difference": float(_money(Decimal(str(it["taxable"])) * Decimal(str(float(it["rate"]) - should)) / 100))})
    return flags


def _save_invoice(inv: InvoiceIn, invoice_id: int | None = None) -> dict:
    b = business()
    cust = get_customer(inv.customer_id)
    supply = "inter" if cust.get("state_code") and cust["state_code"] != b["state_code"] else "intra"
    lines, tot = _build_lines(inv, supply)
    with _lock:
        con = db()
        if invoice_id is None:
            number = _next_number(b["invoice_prefix"], inv.date.isoformat())
            cur = con.execute("INSERT INTO invoices (number, customer_id, date, status, supply, notes, taxable, cgst, sgst, "
                              "igst, total, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                              (number, inv.customer_id, inv.date.isoformat(), inv.status, supply, inv.notes,
                               *(float(tot[k]) for k in ("taxable", "cgst", "sgst", "igst", "total")), _now()))
            invoice_id = cur.lastrowid
        else:
            con.execute("UPDATE invoices SET customer_id=?, date=?, status=?, supply=?, notes=?, taxable=?, cgst=?, sgst=?, "
                        "igst=?, total=? WHERE id=?", (inv.customer_id, inv.date.isoformat(), inv.status, supply,
                                                      inv.notes, *(float(tot[k]) for k in
                                                                   ("taxable", "cgst", "sgst", "igst", "total")),
                                                      invoice_id))
            con.execute("DELETE FROM invoice_items WHERE invoice_id = ?", (invoice_id,))
        con.executemany("INSERT INTO invoice_items (invoice_id, product_id, entry_id, description, hsn, qty, unit, price, "
                        "rate, taxable, cgst, sgst, igst, total) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(invoice_id, ln["product_id"], ln["entry_id"], ln["description"], ln["hsn"], ln["qty"],
                          ln["unit"], ln["price"], ln["rate"], *(float(ln[k]) for k in
                                                                 ("taxable", "cgst", "sgst", "igst", "total")))
                         for ln in lines])
        con.commit()
    return get_invoice(invoice_id)


INVOICE_SQL = """SELECT i.*, c.name AS customer_name, c.gstin AS customer_gstin, c.state_code AS customer_state_code
  FROM invoices i LEFT JOIN customers c ON c.id = i.customer_id"""


@router.get("/invoices")
def list_invoices(search: str = "", status: str | None = None, limit: int = Query(200, le=1000)):
    s = f"%{search.strip()}%"
    sql = INVOICE_SQL + " WHERE (i.number LIKE ? OR c.name LIKE ?)"
    args: list = [s, s]
    if status:
        sql += " AND i.status = ?"
        args.append(status)
    rows = q(sql + " ORDER BY i.date DESC, i.id DESC LIMIT ?", (*args, limit))
    flagged = {f["invoice_id"] for f in all_flags()}
    for r in rows:
        r["flagged"] = r["id"] in flagged
    return rows


@router.get("/invoices/{iid}")
def get_invoice(iid: int):
    inv = q1(INVOICE_SQL + " WHERE i.id = ?", (iid,))
    if not inv:
        raise HTTPException(404, "Invoice not found")
    inv["items"] = q("SELECT * FROM invoice_items WHERE invoice_id = ? ORDER BY id", (iid,))
    inv["customer"] = get_customer(inv["customer_id"]) if inv["customer_id"] else None
    inv["business"] = business()
    inv["flags"] = _audit(inv, inv["items"])
    hsn = {}
    for it in inv["items"]:
        k = (it["hsn"] or "-", it["rate"])
        h = hsn.setdefault(k, {"hsn": k[0], "rate": k[1], "taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "igst": 0.0})
        for f in ("taxable", "cgst", "sgst", "igst"):
            h[f] = round(h[f] + it[f], 2)
    inv["hsn_summary"] = list(hsn.values())
    return inv


@router.post("/invoices", status_code=201)
def create_invoice(inv: InvoiceIn):
    return _save_invoice(inv)


@router.put("/invoices/{iid}")
def update_invoice(iid: int, inv: InvoiceIn):
    if get_invoice(iid)["status"] != "draft":
        raise HTTPException(409, "Only drafts can be edited; cancel and re-issue instead")
    return _save_invoice(inv, iid)


@router.patch("/invoices/{iid}")
def set_status(iid: int, s: StatusIn):
    get_invoice(iid)
    ex("UPDATE invoices SET status = ? WHERE id = ?", (s.status, iid))
    return get_invoice(iid)


@router.delete("/invoices/{iid}", status_code=204)
def delete_invoice(iid: int):
    if get_invoice(iid)["status"] != "draft":
        raise HTTPException(409, "Only drafts can be deleted; cancel issued invoices instead")
    ex("DELETE FROM invoices WHERE id = ?", (iid,))


@router.post("/invoices/preview")
def preview_invoice(inv: InvoiceIn):
    """Totals and per-line rates for the editor, without saving."""
    b = business()
    cust = get_customer(inv.customer_id)
    supply = "inter" if cust.get("state_code") and cust["state_code"] != b["state_code"] else "intra"
    lines, tot = _build_lines(inv, supply)
    return {"supply": supply, "lines": [{**ln, **{k: float(ln[k]) for k in ("taxable", "cgst", "sgst", "igst", "total")}}
                                        for ln in lines],
            **{k: float(v) for k, v in tot.items()}}


def all_flags() -> list[dict]:
    flags = []
    for inv in q("SELECT * FROM invoices WHERE status IN ('issued','paid')"):
        flags += _audit(inv, q("SELECT * FROM invoice_items WHERE invoice_id = ?", (inv["id"],)))
    return flags


# ---------------------------------------------------------------- dashboard, search, activity
def _month_add(d: dt.date, n: int) -> dt.date:
    m = d.month - 1 + n
    return dt.date(d.year + m // 12, m % 12 + 1, 1)


@router.get("/dashboard")
def dashboard():
    today = dt.date.today()
    m0 = today.replace(day=1).isoformat()
    live = "status IN ('issued','paid')"
    month = q1(f"SELECT COUNT(*) n, COALESCE(SUM(taxable),0) taxable, COALESCE(SUM(cgst+sgst+igst),0) gst, "
               f"COALESCE(SUM(total),0) total FROM invoices WHERE {live} AND date >= ?", (m0,))
    prev_start = _month_add(today.replace(day=1), -1).isoformat()
    prev = q1(f"SELECT COALESCE(SUM(taxable),0) taxable, COALESCE(SUM(cgst+sgst+igst),0) gst FROM invoices "
              f"WHERE {live} AND date >= ? AND date < ?", (prev_start, m0))
    outstanding = q1("SELECT COUNT(*) n, COALESCE(SUM(total),0) total FROM invoices WHERE status = 'issued'")
    series = []
    for k in range(-5, 1):
        a, b = _month_add(today.replace(day=1), k), _month_add(today.replace(day=1), k + 1)
        r = q1(f"SELECT COALESCE(SUM(taxable),0) taxable, COALESCE(SUM(cgst),0) cgst, COALESCE(SUM(sgst),0) sgst, "
               f"COALESCE(SUM(igst),0) igst FROM invoices WHERE {live} AND date >= ? AND date < ?",
               (a.isoformat(), b.isoformat()))
        series.append({"month": a.strftime("%b %Y"), **{k2: round(v, 2) for k2, v in r.items()}})
    slabs = q(f"SELECT ii.rate, ROUND(SUM(ii.taxable),2) taxable, ROUND(SUM(ii.cgst+ii.sgst+ii.igst),2) gst FROM "
              f"invoice_items ii JOIN invoices i ON i.id = ii.invoice_id WHERE i.{live.replace('status', 'status')} "
              f"GROUP BY ii.rate ORDER BY ii.rate")
    products = list_products()
    catalog_alerts = [{"id": p["id"], "name": p["name"], "saved_rate": p["saved_rate"], "current_rate": p["current_rate"],
                       "change_note": (p["official"] or {}).get("change_note"),
                       "source": (p["official"] or {}).get("source")} for p in products if p["compliance"] == "rate_changed"]
    flags = all_flags()
    entry_ids = {p["entry_id"] for p in products if p.get("entry_id")}
    law = [dict(g, items=[entry_brief(e) for e in g["items"]],
                affects=[p["name"] for p in products if p.get("entry_id") in {e["entry_id"] for e in g["items"]}])
           for g in table().changes() if not g.get("overhaul")]
    return {
        "today": today.isoformat(), "business": business(),
        "kpis": {"sales_month": round(month["taxable"], 2), "gst_month": round(month["gst"], 2),
                 "invoices_month": month["n"], "sales_prev": round(prev["taxable"], 2), "gst_prev": round(prev["gst"], 2),
                 "outstanding": round(outstanding["total"], 2), "outstanding_n": outstanding["n"],
                 "customers": q1("SELECT COUNT(*) n FROM customers")["n"], "products": len(products),
                 "products_ok": sum(p["compliance"] == "ok" for p in products),
                 "issues": len(catalog_alerts) + len(flags) + sum(p["compliance"] == "unmapped" for p in products)},
        "series": series, "slabs": slabs, "catalog_alerts": catalog_alerts, "invoice_flags": flags,
        "unmapped": [{"id": p["id"], "name": p["name"]} for p in products if p["compliance"] == "unmapped"],
        "law_updates": law, "catalog_entries": sorted(entry_ids),
        "recent_invoices": list_invoices(limit=6),
        "recent_activity": q("SELECT * FROM activity WHERE id IN (SELECT MAX(id) FROM activity "
                             "GROUP BY lower(trim(question))) ORDER BY id DESC LIMIT 6"),
    }


@router.get("/search")
def search(q_: str = Query("", alias="q")):
    s = q_.strip()
    if len(s) < 2:
        return {"customers": [], "products": [], "invoices": [], "entries": []}
    return {"customers": list_customers(s)[:5], "products": list_products(s)[:5],
            "invoices": list_invoices(search=s, limit=5), "entries": table().search(s, 5)}


def log_activity(question: str, result: dict, answer: str | None) -> None:
    e = result.get("verified_entry") or result.get("suggested_entry")
    rate = result.get("model_rate") if result.get("status") == "verified" else (e or {}).get("gst_rate")
    ex("INSERT INTO activity (kind, question, rate, status, entry_id, answer, created_at) VALUES ('ask',?,?,?,?,?,?)",
       (question, rate, result.get("status"), (e or {}).get("entry_id"), answer, _now()))


@router.get("/activity")
def activity(limit: int = Query(50, le=500)):
    rows = q("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["rate_label"] = fmt_rate(r["rate"]) if r["rate"] is not None else None
    return rows


@router.post("/demo/reset")
def reset_demo():
    with _lock:
        con = db()
        con.executescript("DELETE FROM invoice_items; DELETE FROM invoices; DELETE FROM products; DELETE FROM customers;"
                          " DELETE FROM activity; DELETE FROM business;")
        seed_demo(con)
    return {"ok": True}


# ---------------------------------------------------------------- demo workspace
def _demo_gstin(state: str, pan: str) -> str:
    first14 = f"{state}{pan}1Z"
    return first14 + gstin_checksum(first14)


def seed_demo(con: sqlite3.Connection) -> None:
    """A fictional trader in Nashik, Maharashtra, with a catalog, customers and invoices (Sep to Dec 2026)."""
    con.execute("INSERT INTO business (id, name, gstin, state_code, address, phone, email, invoice_prefix, demo) "
                "VALUES (1, 'Saathi Traders (demo)', ?, '27', 'Shop 4, Market Yard, Nashik 422001', '', '', 'ST', 1)",
                (_demo_gstin("27", "ABCDE1234F"),))
    customers = [
        ("Godavari Agro Services (demo)", _demo_gstin("27", "AAGCG1111K"), "27", "Nashik"),
        ("Kaveri Kirana Stores (demo)", _demo_gstin("27", "AAKFK2222L"), "27", "Pune"),
        ("Narmada Farm Equipment (demo)", _demo_gstin("24", "AANFN3333M"), "24", "Vadodara"),
        ("Tungabhadra Hardware (demo)", _demo_gstin("29", "AATFT4444N"), "29", "Hubballi"),
        ("Walk-in customer", None, "27", "Nashik"),
    ]
    cids = []
    for name, g, st, city in customers:
        cids.append(con.execute("INSERT INTO customers (name, gstin, state_code, address, created_at) VALUES (?,?,?,?,?)",
                                (name, g, st, city, "2026-09-01T10:00:00")).lastrowid)
    T = table()
    catalog = [  # name, sku, unit, price, entry_id, saved_rate (None = current), saved_on
        ("Pure cow ghee 1 L", "GHEE-1L", "jar", 640, "9/2025/I/7", None, "2026-09-01"),
        ("Whole wheat atta 10 kg (packed)", "ATTA-10", "bag", 420, "9/2025/I/51", None, "2026-09-01"),
        ("Basmati rice 5 kg (packed)", "RICE-5", "bag", 560, "9/2025/I/48", None, "2026-09-01"),
        ("Assam tea 1 kg", "TEA-1K", "pack", 480, "9/2025/I/34", None, "2026-09-01"),
        ("Isabgol (psyllium) seeds 500 g", "ISB-500", "pack", 210, "03/2026/EXEMPT/87A", None, "2026-11-02"),
        ("Retreaded tractor tyre 13.6-28", "TYR-RT136", "pcs", 9800, "02/2026/I/272A", 18.0, "2026-09-01"),
        ("Solar water heater 200 L", "SWH-200", "unit", 18500, "9/2025/I/428", None, "2026-09-01"),
        ("Vacuum cleaner 1200 W", "VAC-1200", "unit", 6200, "9/2025/II/481", None, "2026-09-01"),
        ("Split AC 1.5 ton", "AC-15", "unit", 34500, "9/2025/II/404", None, "2026-09-01"),
        ("Portland cement 50 kg", "CEM-50", "bag", 380, "9/2025/II/9", None, "2026-09-01"),
        ("Toothpaste 150 g", "TP-150", "pcs", 95, "9/2025/II/63", None, "2026-09-01"),
        ("Bathing soap bar 4 x 100 g", "SOAP-4", "pack", 160, "9/2025/I/251", None, "2026-09-01"),
        ("Hand-made jute bags", "JUTE-B", "pcs", 120, None, 5.0, "2026-09-01"),
    ]
    pids = {}
    for name, sku, unit, price, eid, saved, on in catalog:
        e = T.get(eid) if eid else None
        rate = saved if saved is not None else (float(e["gst_rate"]) if e else None)
        pids[sku] = con.execute("INSERT INTO products (name, sku, unit, price, entry_id, hsn, saved_rate, rate_saved_on, "
                                "created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                                (name, sku, unit, price, eid, e["hsn"] if e else "4202", rate, on,
                                 f"{on}T09:00:00")).lastrowid
    con.commit()
    # invoices: (customer index, date, status, [(sku, qty, rate override or None)])
    plan = [
        (0, "2026-09-12", "paid", [("TYR-RT136", 2, None), ("CEM-50", 40, None)]),
        (1, "2026-09-25", "paid", [("GHEE-1L", 24, None), ("ATTA-10", 30, None), ("TEA-1K", 20, None)]),
        (2, "2026-10-08", "paid", [("SWH-200", 3, None), ("TYR-RT136", 4, None)]),
        (3, "2026-10-21", "paid", [("VAC-1200", 6, None), ("AC-15", 2, None)]),
        (1, "2026-10-30", "paid", [("RICE-5", 40, None), ("SOAP-4", 50, None), ("TP-150", 60, None)]),
        (0, "2026-11-06", "paid", [("TYR-RT136", 3, 18.0), ("CEM-50", 60, None)]),          # stale 18% after 1 Nov
        (4, "2026-11-14", "paid", [("GHEE-1L", 2, None), ("ISB-500", 3, None)]),
        (2, "2026-11-22", "issued", [("TYR-RT136", 6, 18.0), ("SWH-200", 2, None)]),        # stale 18% after 1 Nov
        (3, "2026-12-03", "issued", [("AC-15", 3, None), ("VAC-1200", 4, None)]),
        (1, "2026-12-09", "issued", [("ATTA-10", 50, None), ("GHEE-1L", 30, None), ("ISB-500", 20, None)]),
        (0, "2026-12-14", "draft", [("TYR-RT136", 2, None), ("SWH-200", 1, None)]),
    ]
    global _conn
    _conn = con
    for ci, date, status, lines in plan:
        _save_invoice(InvoiceIn(customer_id=cids[ci], date=dt.date.fromisoformat(date), status=status, items=[
            ItemIn(product_id=pids[s], qty=n, price=q1("SELECT price FROM products WHERE id=?", (pids[s],))["price"],
                   rate=r) for s, n, r in lines]))
    for qs, eid, rate in [("Retreaded tractor tyres ka GST?", "02/2026/I/272A", 5.0),
                          ("Isabgol ke beej pe GST?", "03/2026/EXEMPT/87A", 0.0),
                          ("GST on split AC", "9/2025/II/404", 18.0)]:
        con.execute("INSERT INTO activity (kind, question, rate, status, entry_id, created_at) VALUES "
                    "('ask',?,?,'verified',?,?)", (qs, rate, eid, "2026-12-15T11:00:00"))
    con.commit()
