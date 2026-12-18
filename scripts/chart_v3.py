"""Results chart for the model card: correct GST rate on the 300 multilingual test questions, per setup.

  .venv/bin/python -I scripts/chart_v3.py OUT.png TAG [TAG ...]   (the last tag is the released model)
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LABEL = {"frontier_gemma-4-31b-it": "Gemma 4 31B, alone",
         "frontier_qwen3.5-397b": "Qwen 3.5 397B, alone",
         "app_v2_8bit": "App before v3 (v2 + search as typed)",
         "base_v3pipe_8bit": "Qwen3.5-2B base + v3 pipeline",
         "v3_8bit": "GST Saathi v3 (2B)",
         "v3f_8bit": "GST Saathi v3 (2B)",
         "base_v3pipe_f_8bit": "Qwen3.5-2B base + v3 pipeline",
         "v4_8bit": "GST Saathi v4 (2B)",
         "v31_8bit": "GST Saathi v3.1 (2B)",
         "v5_8bit": "GST Saathi v5 (2B, previous release)",
         "v6_8bit": "GST Saathi v6 (2B)",
         "v7_8bit": "GST Saathi v7 (2B, released)",
         "v3_4b_4bit": "GST Saathi v3 on 4B (4-bit)"}
out, tags = Path(sys.argv[1]), sys.argv[2:]
vals = [json.loads((ROOT / f"eval/v3/{t}_summary.json").read_text())["native"]["rate"] for t in tags]

TEXT, MUTED, GRID, SERIES, OTHER = "#191919", "#666666", "#e6e6e6", "#257de0", "#b9c3d0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5})
fig, ax = plt.subplots(figsize=(8, 0.5 * len(tags) + 1.3), dpi=200)
y = list(range(len(tags)))[::-1]
colors = [SERIES if i == len(tags) - 1 else OTHER for i in range(len(tags))]
ax.barh(y, vals, height=0.56, color=colors, edgecolor="white", linewidth=2)
for yi, v, c in zip(y, vals, colors):
    ax.text(v + 1.2, yi, f"{v:.1f}%", va="center", ha="left", color=TEXT,
            fontweight="bold" if c == SERIES else "normal")
ax.set_yticks(y, [LABEL.get(t, t) for t in tags], color=TEXT)
ax.set_xlim(0, 105)
ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], color=MUTED)
ax.xaxis.grid(True, color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(GRID)
ax.tick_params(length=0)
fig.text(0.01, 0.97, "Correct GST rate on 300 held-out questions in 12 Indian scripts", ha="left", va="top",
         fontsize=12, fontweight="bold", color=TEXT)
fig.text(0.01, 0.905, "25 per language, translated with Adaption · same questions for every setup · rates in force 17 Dec 2026",
         ha="left", va="top", fontsize=8.5, color=MUTED)
fig.tight_layout(rect=(0, 0, 1, 0.86))
fig.savefig(out, facecolor="white")
print("wrote", out)
