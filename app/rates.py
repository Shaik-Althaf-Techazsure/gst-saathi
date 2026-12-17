"""The official GST goods rate table: loading, search, filters and change history."""
from __future__ import annotations

import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AS_OF = "17 Dec 2026"
DATES = {"2025-09-22": "22 Sep 2025", "2026-02-01": "1 Feb 2026", "2026-05-01": "1 May 2026",
         "2026-11-01": "1 Nov 2026"}
SCHEDULE_LABEL = {"I": "Schedule I", "II": "Schedule II", "III": "Schedule III", "IV": "Schedule IV",
                  "V": "Schedule V", "VI": "Schedule VI", "EXEMPT": "Exemption schedule",
                  "EXEMPT_LIST1": "Exemption Annexure I (life-saving drugs)",
                  "EXEMPT_LIST2": "Exemption Annexure II (handmade musical instruments)"}

NOTIF_DATE = {"19/2025-Central Tax (Rate)": "2026-02-01", "01/2026-Central Tax (Rate)": "2026-05-01",
              "02/2026-Central Tax (Rate)": "2026-11-01", "03/2026-Central Tax (Rate)": "2026-11-01"}
TOK = re.compile(r"[a-z0-9]+")
STOP = set("the a an of and or for in on to with is what gst rate rates kya hai ka ki ke par pe kitna "
           "lagta lagega now abhi current please tell me my i sell shop bill how much tax today on".split())
# everyday Hindi/Hinglish names -> words used in the notifications
SYN = {"isabgol": "psyllium isobgol", "isabgul": "psyllium isobgol", "isapgol": "psyllium isobgol",
       "beej": "seeds", "bij": "seeds", "chawal": "rice", "doodh": "milk", "dudh": "milk", "atta": "flour wheat",
       "maida": "flour wheat", "sabun": "soap", "tel": "oil", "cheeni": "sugar", "chini": "sugar", "namak": "salt",
       "kapda": "fabrics", "kapde": "garments apparel", "joota": "footwear", "joote": "footwear",
       "chappal": "footwear", "dawai": "medicaments", "dawa": "medicaments", "makhan": "butter", "dahi": "curd",
       "gehun": "wheat", "dal": "pulses leguminous", "mithai": "sweetmeats", "khaad": "fertilisers",
       "beedi": "biris", "bidi": "biris", "chai": "tea", "patti": "leaves", "cycle": "bicycles",
       "gaadi": "motor vehicles", "phone": "telephones", "mobile": "telephones", "tyre": "tyres",
       "kitab": "books", "kitabein": "books", "sona": "gold", "chandi": "silver", "ghee": "ghee butter"}


def toks(s: str) -> list[str]:
    out = []
    for t in TOK.findall(s.lower()):
        if t in STOP or len(t) < 2:
            continue
        out.extend(SYN.get(t, t).split())
    return out


def fmt_rate(r: float) -> str:
    return "Nil" if r == 0 else f"{r:g}%"


class RateTable:
    def __init__(self, path: str | Path):
        t = pd.read_csv(path, dtype=str).fillna("")
        for c in ("gst_rate", "cgst_rate", "sgst_rate", "igst_rate"):
            t[c] = t[c].astype(float)
        t["hsn_digits"] = t.hsn.str.replace(r"\D", "", regex=True)
        t["schedule_label"] = t.schedule.map(SCHEDULE_LABEL).fillna(t.schedule)
        t["effective_label"] = t.effective_from.map(DATES).fillna(t.effective_from)
        t["changed"] = t.change_note.str.contains(r"Moved|Exempted|carved", case=False, regex=True)
        self.t = t.reset_index(drop=True)
        self.docs = [toks(f"{r.description} {r.hsn}") for r in self.t.itertuples()]
        self.df = Counter(w for d in self.docs for w in set(d))
        self.n = len(self.docs)
        self.avg = sum(map(len, self.docs)) / self.n

    # ---- records ----
    def record(self, i: int, score: float | None = None) -> dict:
        r = self.t.iloc[i]
        d = {k: r[k] for k in ("entry_id", "schedule", "sno", "hsn", "description", "gst_rate", "cgst_rate",
                               "sgst_rate", "igst_rate", "source", "effective_from", "amended_by",
                               "change_note", "schedule_label", "effective_label")}
        d["changed"] = bool(r["changed"])
        d["rate_label"] = fmt_rate(r["gst_rate"])
        if score is not None:
            d["score"] = round(score, 2)
        return d

    def get(self, entry_id: str) -> dict | None:
        idx = self.t.index[self.t.entry_id == entry_id]
        return self.record(int(idx[0])) if len(idx) else None

    # ---- search ----
    def scores(self, q: str) -> list[float]:
        qt = toks(q)
        digits = re.findall(r"\d{4,8}", q.replace(" ", "")) if re.search(r"\d{4}", q) else []
        out = []
        for i, d in enumerate(self.docs):
            tf = Counter(d)
            s = 0.0
            for w in qt:
                if w in tf:
                    idf = math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))
                    s += idf * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * len(d) / self.avg))
            # short, specific entries fully named by the question beat long catch-all entries
            words = {w for w in d if not w.isdigit()}
            if 0 < len(words) <= 12:
                s += 3 * len(words & set(qt)) / len(words)
            hd = self.t.hsn_digits.iat[i]
            for dg in digits:
                if dg[:4] and dg[:4] in hd:
                    s += 6 + (2 if dg in hd else 0)
            out.append(s)
        return out

    def search(self, q: str, k: int = 5) -> list[dict]:
        sc = self.scores(q)
        top = sorted(range(self.n), key=lambda i: -sc[i])[:k]
        return [self.record(i, sc[i]) for i in top if sc[i] > 0]

    def by_hsn(self, code: str) -> list[dict]:
        code = re.sub(r"\D", "", code)
        if len(code) < 4:
            return []
        hit = self.t.index[self.t.hsn_digits.str.contains(code[:4], regex=False)]
        return [self.record(int(i)) for i in hit[:20]]

    def browse(self, q: str = "", rate: float | None = None, changed: bool = False,
               limit: int = 25, offset: int = 0) -> dict:
        t = self.t
        mask = pd.Series(True, index=t.index)
        if rate is not None:
            mask &= t.gst_rate == rate
        if changed:
            mask &= t.change_note != ""
        idx = list(t.index[mask])
        if q.strip():
            sc = self.scores(q)
            idx = [i for i in sorted(idx, key=lambda i: -sc[i]) if sc[i] > 0]
        total = len(idx)
        return {"total": total, "offset": offset, "limit": limit,
                "items": [self.record(int(i)) for i in idx[offset:offset + limit]]}

    # ---- summaries ----
    def changes(self) -> list[dict]:
        groups = []
        ch = self.t[self.t.change_note != ""]
        for eff, g in ch.groupby(ch.amended_by.where(ch.amended_by != "", ch.source)):
            eff_date = NOTIF_DATE.get(eff, g.iloc[0].effective_from)
            groups.append({"notification": eff, "effective_from": eff_date,
                           "effective_label": DATES.get(eff_date, eff_date),
                           "items": [self.record(int(i)) for i in g.index]})
        overhaul = self.t[self.t.effective_from == "2025-09-22"].groupby("gst_rate").size()
        groups.append({"notification": "9/2025 and 10/2025-Central Tax (Rate)", "effective_from": "2025-09-22",
                       "effective_label": DATES["2025-09-22"], "overhaul": True,
                       "counts": {fmt_rate(k): int(v) for k, v in overhaul.items()}, "items": []})
        return sorted(groups, key=lambda g: g["effective_from"], reverse=True)

    def meta(self) -> dict:
        counts = self.t.groupby("gst_rate").size()
        return {"as_of": AS_OF, "entries": self.n,
                "by_rate": [{"rate": float(k), "label": fmt_rate(k), "count": int(v)} for k, v in counts.items()],
                "changed_2026": int((self.t.change_note != "").sum())}


@lru_cache(maxsize=1)
def table() -> RateTable:
    return RateTable(os.getenv("RATE_TABLE", ROOT / "data/processed/rate_table.csv"))
