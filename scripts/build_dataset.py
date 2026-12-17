"""Turn the verified rate table into a seed SFT dataset (prompt, completion) plus a
held-out test set whose questions are phrased with *different* templates.

Every completion is generated from the table, never by a model, so each label is
traceable to a notification entry.

Run: .venv/bin/python -I scripts/build_dataset.py data/processed
"""
import random
import re
import sys
from pathlib import Path

import pandas as pd

D = Path(sys.argv[1])
rng = random.Random(17)
t = pd.read_csv(D / "rate_table.csv", dtype=str).fillna("")
t["gst_rate"] = t.gst_rate.astype(float)
t["cgst_rate"] = t.cgst_rate.astype(float)

SCHED_NAME = {"I": "Schedule I", "II": "Schedule II", "III": "Schedule III", "IV": "Schedule IV",
              "V": "Schedule V", "VI": "Schedule VI", "EXEMPT": "the Schedule",
              "EXEMPT_LIST1": "Annexure I (life-saving drugs)",
              "EXEMPT_LIST2": "Annexure II (handmade musical instruments)"}
DATE = {"2025-09-22": "22 Sep 2025", "2026-02-01": "1 Feb 2026", "2026-05-01": "1 May 2026",
        "2026-11-01": "1 Nov 2026"}


def pct(x: float) -> str:
    return f"{x:g}%"


def short(desc: str, n: int = 90) -> str:
    d = re.sub(r"^All goods( i\.e\.|,)?\s*", "", desc).strip(" ,;")
    d = re.split(r";|\. Explanation|Explanation", d)[0].strip(" ,.")
    if len(d) > n:
        d = d[:n].rsplit(" ", 1)[0] + "..."
    return d[0].lower() + d[1:] if d and not d[:2].isupper() else d


def generic(desc: str) -> bool:
    return bool(re.match(r"^All goods(,| other| \[)|^Other|^Parts", desc)) or len(short(desc)) < 12


def item(r) -> str:
    """How a person would name the item; generic entries need the HSN to make sense."""
    s = short(r.description)
    if generic(r.description) and r.hsn:
        return f"{s} (HSN {r.hsn})"
    return s


def answer(r) -> str:
    g = r.gst_rate
    if g == 0:
        head = "GST: Nil (exempt)"
    else:
        head = (f"GST: {pct(g)} (CGST {pct(r.cgst_rate)} + SGST {pct(r.cgst_rate)} within a state; "
                f"IGST {pct(g)} for inter-state supply)")
    lines = [head]
    if r.hsn:
        lines.append(f"HSN: {r.hsn}")
    lines.append(f"Entry: {r.description}")
    when = DATE.get(r.effective_from, r.effective_from)
    lines.append(f"Source: {SCHED_NAME.get(r.schedule, r.schedule)}, S. No. {r.sno}, "
                 f"Notification No. {r.source}, in force from {when}.")
    if r.change_note:
        by = r.amended_by or r.source
        lines.append(f"Change: {r.change_note} (Notification No. {by}).")
    lines.append("Note: The rate depends on the exact description and HSN classification of your "
                 "goods; check borderline cases with a GST practitioner.")
    return "\n".join(lines)


TRAIN_T = [
    "What is the GST rate on {item}?",
    "{item} par GST kitna lagta hai?",
    "I sell {item}. How much GST should I charge?",
    "GST on {item} after the GST 2.0 changes?",
    "Current GST rate for {item}, with CGST/SGST split please.",
    "{item} ka GST rate kya hai abhi?",
]
TEST_T = [
    "How much tax does {item} attract under GST today?",
    "Mere shop mein {item} bikta hai, bill pe kitna GST lagana hai?",
    "Tell me the applicable GST and HSN for {item}.",
    "Is GST on {item} 5%, 18% or something else now?",
]
HSN_T = "What is the GST rate for HSN {hsn}?"
CHANGE_T = ["Did the GST rate on {item} change recently?", "{item} ka GST kab badla aur ab kitna hai?"]

hsn_counts = t.hsn.value_counts()
changed = t[t.change_note.str.contains("Moved|Exempted|moved|carved", regex=True)]

# Held-out test: every changed entry + a stratified sample of the rest.
rest = t.drop(changed.index)
test_ids = set(changed.index) | set(
    rest.groupby("gst_rate", group_keys=False).apply(lambda g: g.sample(min(len(g), max(3, int(len(g) * 0.12))), random_state=7)).index)

train_rows, test_rows = [], []
for i, r in t.iterrows():
    a, it = answer(r), item(r)
    base = dict(entry_id=r.entry_id, gst_rate=r.gst_rate, hsn=r.hsn, changed=bool(r.change_note), completion=a)
    # training: two templates per entry (every entry, so the model can learn the full table)
    for tpl in rng.sample(TRAIN_T, 2):
        train_rows.append(dict(base, prompt=tpl.format(item=it), split="train"))
    if r.hsn and hsn_counts.get(r.hsn, 0) == 1 and re.match(r"^\d[\d ]+$", r.hsn):
        train_rows.append(dict(base, prompt=HSN_T.format(hsn=r.hsn), split="train"))
    if r.change_note:
        train_rows.append(dict(base, prompt=CHANGE_T[0].format(item=it), split="train"))
    # test: unseen phrasings
    if i in test_ids:
        test_rows.append(dict(base, prompt=rng.choice(TEST_T).format(item=it), split="test"))
        if r.change_note:
            test_rows.append(dict(base, prompt=CHANGE_T[1].format(item=it), split="test"))

train = pd.DataFrame(train_rows).sample(frac=1, random_state=3).reset_index(drop=True)
test = pd.DataFrame(test_rows).reset_index(drop=True)
cols = ["prompt", "completion", "entry_id", "gst_rate", "hsn", "changed", "split"]
train[cols].to_csv(D / "seed_train.csv", index=False)
test[cols].to_csv(D / "test.csv", index=False)
print("train rows:", len(train), "| test rows:", len(test), "| changed entries:", len(changed))
print(test.groupby("gst_rate").size().to_string())
print("\n--- sample train row ---\n", train.prompt[0], "\n>>>\n", train.completion[0])
ch = train[train.changed].iloc[0]
print("\n--- sample changed row ---\n", ch.prompt, "\n>>>\n", ch.completion)
