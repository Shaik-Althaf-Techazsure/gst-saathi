"""The three demo bills on the app's "Check a bill" page (app/static/samples/), with everyday items a shop buys.

  .venv/bin/python -I scripts/make_sample_bills.py

Fictional sellers and GSTINs. Each bill has lines billed at an old rate: the abolished 12% and 28% slabs, and a
retreaded tractor tyre still at 18% after the 1 Nov 2026 cut to 5% (Notification 02/2026). The plain bill's seller
GSTIN has a typo (its check digit fails). All three are billed to the app's demo business, so they read as bills it
received. These are demo pictures, not part of the benchmark (data/bills).
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import make_bills as mb  # noqa: E402
from app.crm import _demo_gstin  # noqa: E402

BUYER, BUYER_GSTIN = "Saathi Traders (demo)", _demo_gstin("27", "ABCDE1234F")  # the app's demo business, Nashik

OUT = ROOT / "app/static/samples"
BILLS = {
    "a4": dict(seller="Mahalakshmi Traders", town="Coimbatore", st="33", inter=True,
               no="INV/26-1187", date="2026-12-04", typo=False, lines=[
                   ("Pure cow ghee 1 Ltr", "0405", 24, 598.0, 12), ("Toothpaste 150 g", "3306", 48, 92.0, 18),
                   ("Namkeen mixture 400 g", "2106", 30, 85.0, 12), ("Toilet soap 100 g", "3401", 72, 34.0, 5),
                   ("Agarbatti 100 sticks", "3307", 40, 55.0, 5)]),
    "thermal": dict(seller="Sri Balaji Hardware", town="Nashik", st="27", inter=False,
                    no="SB/26-0412", date="2026-12-11", typo=False, lines=[
                        ("Portland cement 50 kg bag", "2523", 20, 372.0, 28), ("Retreaded tractor tyre", "4012", 2, 9650.0, 18),
                        ("Bicycle 26 inch", "8712", 3, 5900.0, 12), ("Umbrella 3-fold", "6601", 10, 260.0, 5)]),
    "plain": dict(seller="Vinayaka Distributors", town="Indore", st="23", inter=True,
                  no="TI/26-2290", date="2026-11-27", typo=True, lines=[
                      ("Exercise notebook 172 pages", "4820", 200, 38.0, 12), ("Split AC 1.5 ton", "8415", 2, 33900.0, 28),
                      ("Chocolate bar 40 g", "1806", 120, 42.0, 18), ("Aluminium pressure cooker 5 L", "7615", 6, 1450.0, 5)]),
}


def bill(rng, k, d):
    lines = []
    for desc, hsn, qty, price, rate in d["lines"]:
        taxable = round(qty * price, 2)
        tax = round(taxable * rate / 100, 2)
        lines.append(dict(description=desc, hsn=hsn, qty=qty, unit_price=price, taxable=taxable, charged_rate=float(rate), tax=tax))
    taxable = round(sum(x["taxable"] for x in lines), 2)
    tax = round(sum(x["tax"] for x in lines), 2)
    return dict(id=k, seller=d["seller"], seller_town=d["town"], seller_state=d["st"], seller_gstin=mb.gstin(rng, d["st"], d["typo"]),
                buyer=BUYER, buyer_town="Nashik", buyer_state="27", buyer_gstin=BUYER_GSTIN, invoice_no=d["no"],
                date=d["date"], inter_state=d["inter"], lines=lines, taxable=taxable, tax=tax, total=round(taxable + tax, 2))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(11)
    for k, d in BILLS.items():
        b = bill(rng, k, d)
        im = {"a4": mb.draw_a4, "thermal": mb.draw_thermal, "plain": mb.draw_plain}[k](b)
        mb.photograph(im, rng).save(OUT / f"bill_{k}.jpg", quality=82)
        print(k, b["seller_gstin"], f"{b['total']:.2f}")


if __name__ == "__main__":
    main()
