"""GST amount calculator (intra-state CGST+SGST, inter-state IGST)."""
from decimal import ROUND_HALF_UP, Decimal


def _r(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calculate(amount: float, rate: float, inclusive: bool = False, supply: str = "intra") -> dict:
    a, r = Decimal(str(amount)), Decimal(str(rate))
    taxable = a / (1 + r / 100) if inclusive else a
    tax = taxable * r / 100
    out = {"taxable_value": _r(taxable), "gst_rate": float(r), "total_tax": _r(tax),
           "invoice_total": _r(taxable + tax), "supply": supply}
    if supply == "inter":
        out.update(igst=_r(tax), cgst=0.0, sgst=0.0)
    else:
        half = tax / 2
        out.update(igst=0.0, cgst=_r(half), sgst=_r(half))
    return out
