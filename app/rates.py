"""The official GST goods rate table: loading, search, filters and change history."""
from __future__ import annotations

import difflib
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


def translit_key(w: str) -> str:
    """Spelling key that ignores common transliteration differences (agarwati/agarbatti, tubla/tabla)."""
    w = w.lower()
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("bh", "b"), ("dh", "d"), ("th", "t"), ("kh", "k"),
                 ("gh", "g"), ("ph", "f"), ("sh", "s"), ("ch", "c"), ("w", "v"), ("z", "j"), ("y", "i"), ("q", "k")):
        w = w.replace(a, b)
    w = re.sub(r"(.)\1+", r"\1", w)  # doubled letters
    return re.sub(r"[aeiou]$", "", w)  # final vowel (dholak/dholki)


def singular(w: str) -> str:
    """Plural -> singular, so "bicycle" finds "Bicycles"."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(ch|sh|x|ss)es$", w):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


# A phrase names its last word: "Bicycles pumps" are pumps, "Portland cement" is cement. The name ends where a
# qualifier starts ("Articles of cement": articles).
QUALIFIER = re.compile(r"\b(?:of|for|with|in|on|used|whether|not|including|having|containing|from|put|suitable|designed|"
                       r"excluding|such|made|as|by|to|which|that|under|than)\b")
GENERIC = set("article part accessory good product preparation material kind similar like other apparatu machine "
              "machinery equipment thereof item set pc no kg box unit".split())
HEAD_BONUS = 1.5  # chosen on training item names (scripts/search_rank_dev.py), confirmed on the dev names


def head_words(description: str) -> set[str]:
    """The things an entry names: the last word of each phrase, singular, without catch-all words."""
    d = re.sub(r"\[[^\]]*\]|\bexplanation\b.*", " ", description.lower(), flags=re.S).split("other than")[0]
    out = set()
    for phrase in re.split(r"[,;:().]|\band\b|\bor\b", d):
        ws = [singular(w) for w in TOK.findall(QUALIFIER.split(phrase)[0]) if not w.isdigit()]
        if ws and len(ws[-1]) > 2 and ws[-1] not in GENERIC:
            out.add(ws[-1])
    return out


def fmt_rate(r: float) -> str:
    return "Nil" if r == 0 else f"{r:g}%"


class RateTable:
    def __init__(self, path: str | Path, rank: str | None = None):
        t = pd.read_csv(path, dtype=str).fillna("")
        for c in ("gst_rate", "cgst_rate", "sgst_rate", "igst_rate"):
            t[c] = t[c].astype(float)
        t["hsn_digits"] = t.hsn.str.replace(r"\D", "", regex=True)
        t["schedule_label"] = t.schedule.map(SCHEDULE_LABEL).fillna(t.schedule)
        t["effective_label"] = t.effective_from.map(DATES).fillna(t.effective_from)
        t["changed"] = t.change_note.str.contains(r"Moved|Exempted|carved", case=False, regex=True)
        self.t = t.reset_index(drop=True)
        # SEARCH_RANK=v1 is the ranking every result before 19 Dec 2026 used: exact words, no bonus for the thing named
        self.v1 = (rank or os.getenv("SEARCH_RANK", "v2")) == "v1"
        self.norm = (lambda w: w) if self.v1 else singular
        self.docs = [[self.norm(w) for w in toks(f"{r.description} {r.hsn}")] for r in self.t.itertuples()]
        self.heads = [set() if self.v1 else head_words(x) for x in self.t.description]
        self.df = Counter(w for d in self.docs for w in set(d))
        self.n = len(self.docs)
        self.avg = sum(map(len, self.docs)) / self.n
        self.words = [{w for w in d if not w.isdigit()} for d in self.docs]
        self.index: dict[str, list[tuple[int, int]]] = {}  # word -> (entry, count)
        for i, d in enumerate(self.docs):
            for w, c in Counter(d).items():
                self.index.setdefault(w, []).append((i, c))
        self.keys: dict[str, list[str]] = {}
        for w in self.df:
            if w.isalpha() and len(w) >= 4:
                self.keys.setdefault(translit_key(w), []).append(w)
        self._fuzzy: dict[str, list[tuple[str, float]]] = {}

    def fuzzy(self, w: str) -> list[tuple[str, float]]:
        """Table words that are spelling variants of a word the table does not contain, with a weight."""
        if w in self._fuzzy:
            return self._fuzzy[w]
        out: list[tuple[str, float]] = []
        if w.isalpha() and len(w) >= 4 and w not in self.df:
            k = translit_key(w)
            for m in difflib.get_close_matches(k, list(self.keys), n=2, cutoff=0.8):
                sim = difflib.SequenceMatcher(None, k, m).ratio()
                out += [(t, 0.8 * sim) for t in self.keys[m]]
        self._fuzzy[w] = out
        return out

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
        qt = [self.norm(w) for w in toks(q)]
        extra = [(t, wt) for w in qt for t, wt in self.fuzzy(w)]  # spelling variants of unknown words
        out = [0.0] * self.n
        for w, wt in [(w, 1.0) for w in qt] + extra:
            idf = math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))
            for i, c in self.index.get(w, ()):
                out[i] += wt * idf * c * 2.2 / (c + 1.2 * (0.25 + 0.75 * len(self.docs[i]) / self.avg))
        qset = set(qt) | {t for t, _ in extra}
        asked = set(qt)
        for i in {i for w in qset for i, _ in self.index.get(w, ())}:
            # short, specific entries fully named by the question beat long catch-all entries
            if 0 < len(self.words[i]) <= 12:
                out[i] += 3 * len(self.words[i] & qset) / len(self.words[i])
            # an entry that names the thing asked about beats one that only mentions it (bicycles, bicycle pumps)
            if self.heads[i] & asked:
                out[i] += HEAD_BONUS
        digits = re.findall(r"\d{4,8}", q.replace(" ", "")) if re.search(r"\d{4}", q) else []
        for dg in digits:
            for i, hd in enumerate(self.t.hsn_digits):
                if dg[:4] in hd:
                    out[i] += 6 + (2 if dg in hd else 0)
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
