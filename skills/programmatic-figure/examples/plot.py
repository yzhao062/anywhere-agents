"""Illustrative discrete score counts and operating points. Requires Matplotlib."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--data", type=Path, default=HERE / "score-counts.csv")
parser.add_argument("--palette", type=Path)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
with args.data.open() as f:
    rows = sorted((float(r["score"]), int(r["negative"]), int(r["positive"])) for r in csv.DictReader(f))
palette = args.palette or HERE.parents[1] / "editable-figure/references/default-palette.json"
colors = json.loads(palette.read_text())["tokens"]
plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42, "svg.fonttype": "none",
                     "text.color": colors["ink"], "axes.labelcolor": colors["ink"],
                     "axes.edgecolor": colors["mutedText"], "xtick.color": colors["mutedText"],
                     "ytick.color": colors["mutedText"]})
fig, (hist, counts) = plt.subplots(1, 2, figsize=(7, 2.8), gridspec_kw={"width_ratios": [1.4, 1]})
fig.subplots_adjust(left=.08, right=.97, bottom=.22, top=.71, wspace=.36)
fig.text(.017, .92, "How many cases meet each score cutoff?", fontsize=13, weight="bold")
fig.text(.018, .83, f"Illustrative data  /  {sum(n+p for _, n, p in rows)} labeled cases", color=colors["mutedText"])
scores, neg, pos = zip(*rows)
cutoffs = (.5, .8)
series = [("Negative", "mint", "mintStroke", neg), ("Positive", "coral", "coralStroke", pos)]
for i, (label, fill, stroke, values) in enumerate(series):
    hist.bar(scores, values, width=.075, bottom=neg if i else None,
             color=colors[fill], edgecolor=colors[stroke], linewidth=.7, label=label)
    for j, cutoff in enumerate(cutoffs):
        n = sum(count for score, count in zip(scores, values) if score >= cutoff)
        y = j + (i-.5)*.33
        counts.barh(y, n, height=.29, color=colors[fill], edgecolor=colors[stroke], linewidth=.7)
        counts.annotate(str(n), (n, y), xytext=(3, 0), textcoords="offset points", va="center", weight="bold")
hist.set(xlabel="Model score", ylabel="Cases", xticks=scores, ylim=(0, max(n+p for _, n, p in rows)*1.12))
for tick, score in zip(hist.get_xticklabels(), scores):
    if score in cutoffs:
        tick.set(color=colors["ink"], weight="bold")
fig.legend(*hist.get_legend_handles_labels(), frameon=False, ncols=2, loc="upper right",
           bbox_to_anchor=(.98, .89), handlelength=1.2, columnspacing=1.4)
for bar in (*hist.patches, *counts.patches):
    if bar.get_height() == 0 or bar.get_width() == 0:
        bar.set_visible(False)
counts.set(yticks=range(len(cutoffs)), yticklabels=[f"≥ {v:g}" for v in cutoffs], xlabel="Flagged cases", ylabel="Cutoff")
counts.invert_yaxis()
counts.margins(x=.16)
for ax, title in [(hist, "a   Cases by score"), (counts, "b   Cases at or above cutoff")]:
    ax.set_title(title, loc="left", fontsize=9, weight="bold")
    ax.set_axisbelow(True)
    ax.grid(axis="y" if ax is hist else "x", color=colors["rule"], linewidth=.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=2.5)
args.out.mkdir(parents=True, exist_ok=True)
for ext in ["pdf", "svg", "png"]:
    fig.savefig(args.out / f"score-cutoffs.{ext}", dpi=180, facecolor="white")
plt.close(fig)
