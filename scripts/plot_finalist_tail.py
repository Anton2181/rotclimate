"""Show which Earth regions the old threshold omitted and how predictions replayed."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

PAPER = "#f7f2e8"
INK = "#263934"
TICKS = "#4e625c"
WAVES = {"W21": ("Ocean temperature", "#42847d"), "W26": ("Land albedo", "#9d674c")}


def plot(data, output):
    results = json.loads(data.read_text())["waves"]
    fig, (coverage, fit) = plt.subplots(1, 2, figsize=(12.7, 5.2), facecolor=PAPER)
    fig.subplots_adjust(left=.085, right=.955, top=.74, bottom=.22, wspace=.32)
    fig.text(.087, .923, "Replaying the finalist score on archived Earth runs", fontsize=24, weight="bold", color=INK)
    fig.text(.087, .859, "Both methods picked the same finalist in these two ensembles", fontsize=12.4, color=TICKS)
    for ax in (coverage, fit):
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6, labelsize=10, colors=TICKS)
    for i, (wave, (label, color)) in enumerate(WAVES.items()):
        r = results[wave]
        kept = r["holdout"]["training_threshold_kept_regions"]
        coverage.barh(i, kept, color="#527e75", height=.39)
        coverage.barh(i, r["regions"] - kept, left=kept, color="#d1ad8c", height=.39)
        coverage.text(kept - 2, i, str(kept), ha="right", va="center", color="white", fontsize=11, weight="bold")
        if r["regions"] - kept > 5:
            coverage.text((kept + r["regions"]) / 2, i, str(r["regions"] - kept), ha="center", va="center", color=INK,
                          fontsize=10)
        else:
            coverage.text(r["regions"] + 1, i, str(r["regions"] - kept), ha="left", va="center", color=INK, fontsize=10)
        values = r["holdout"]
        observed = values["measured_score"]
        estimated = values["comparisons"]["all_regions"]["estimates"]
        fit.scatter(observed, estimated, label=f"{label} · {len(observed)}", color=color, s=35, zorder=3,
                    edgecolors=PAPER, linewidths=.7)
    coverage.set_title("Regions considered for the five-region penalty", loc="left", color=INK, fontsize=14, pad=12)
    coverage.set(yticks=np.arange(len(WAVES)), yticklabels=list(WAVES), xlim=(0, 100),
                 xticks=(0, 25, 50, 75, 100), xlabel="Scored regions")
    coverage.invert_yaxis()
    coverage.xaxis.grid(color="#e0d9ce", linewidth=.7)
    coverage.set_axisbelow(True)
    coverage.legend(handles=[Patch(color="#527e75", label="Kept by the old screen"),
                             Patch(color="#d1ad8c", label="Excluded by the old screen")],
                    loc="lower left", bbox_to_anchor=(-.012, -.36), frameon=False, ncol=2, labelcolor=INK, fontsize=9.6)
    fit.set_title("Predictions for held-out candidates", loc="left", color=INK, fontsize=14, pad=12)
    fit.plot([1.01, 1.18], [1.01, 1.18], color="#afa392", linewidth=1.2, linestyle="--")
    fit.set(xlim=(1.01, 1.18), ylim=(1.01, 1.18), xlabel="Measured finalist score", ylabel="Predicted finalist score")
    fit.grid(color="#e0d9ce", linewidth=.7)
    fit.set_axisbelow(True)
    fit.legend(loc="lower left", bbox_to_anchor=(-.01, -.36), frameon=False, ncol=2, labelcolor=INK, fontsize=9.6)
    fig.text(.087, .026, "The all-region and screened predictions overlap at all 17 points shown.", color=TICKS, fontsize=10)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plot(args.data, args.out)
