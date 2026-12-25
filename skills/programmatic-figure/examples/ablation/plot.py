"""Plot aligned ablation panels from illustrative per-seed measurements."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--data", type=Path, default=HERE / "seeds.csv")
parser.add_argument("--palette", type=Path)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
with args.data.open(newline="") as stream:
    records = list(csv.DictReader(stream))
palette = args.palette or HERE.parents[2] / "editable-figure/references/default-palette.json"
colors = json.loads(palette.read_text())["tokens"]
configs = list(dict.fromkeys(r["configuration"] for r in records))
plt.rcParams.update({"font.size": 8, "text.color": colors["ink"], "axes.labelcolor": colors["ink"],
                     "axes.edgecolor": colors["mutedText"], "xtick.color": colors["mutedText"],
                     "ytick.color": colors["ink"]})
fig, axes = plt.subplots(1, 2, figsize=(6.75, 2.3), sharey=True)
fig.subplots_adjust(left=.19, right=.88, bottom=.24, top=.79, wspace=.55)
fig.text(.025, .90, "Illustrative ablation", size=10, weight="bold")
fig.text(.97, .90, "Circles show individual seeds. Triangles mark means over observed seeds.",
         ha="right", color=colors["mutedText"])
for ax, (field, label, digits) in zip(axes, [("auroc", "AUROC (higher is better)", 2),
                                            ("latency_ms", "Latency, ms (lower is better)", 1)]):
    for y, config in enumerate(configs):
        values = [float(r[field]) for r in records if r["configuration"] == config and r[field]]
        if not values:
            ax.text(.5, y, "n/a", transform=ax.get_yaxis_transform(), ha="center", va="center")
            continue
        fill, edge = ("coral", "coralStroke") if config == "Full" else ("mint", "mintStroke")
        ax.scatter(values, [y]*len(values), s=26, facecolor=colors[fill], edgecolor=colors[edge], zorder=2)
        avg = mean(values)
        ax.scatter(avg, y-.26, marker="v", s=23, linewidth=0, color=colors["ink"], zorder=3)
        ax.text(1.04, y, f"{avg:.{digits}f}  (n={len(values)})",
                transform=ax.get_yaxis_transform(), va="center", size=7.5)
    ax.set_xlabel(label, fontsize=8.5)
    ax.grid(axis="y", color=colors["rule"], linewidth=.7)
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.tick_params(length=0, labelsize=8, pad=5)
    ax.margins(x=.12)
axes[0].xaxis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 5, 10]))
axes[1].xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
axes[0].set(yticks=range(len(configs)), yticklabels=configs, ylim=(len(configs)-.55, -.55))
args.out.mkdir(parents=True, exist_ok=True)
with plt.rc_context({"pdf.fonttype": 42, "svg.fonttype": "none"}):
    for ext in ("png", "pdf", "svg"):
        fig.savefig(args.out / f"ablation.{ext}", dpi=180)
plt.close(fig)
