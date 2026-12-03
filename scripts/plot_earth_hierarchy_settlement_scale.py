"""Plot changes in held-out hierarchy prediction from adding settlement scale."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

TITLES = {"beyond_local": "Any tier beyond the local community",
          "three_or_more": "Three or more tiers beyond the local community"}


def gain(scores):
    return scores["population"]["log_loss"] - scores["settlement"]["log_loss"]


def plot(source, output):
    result = json.loads(source.read_text())
    primary = result["primary"]
    reduced = result["no_large_urban_codes"]
    regions = tuple(primary["targets"]["beyond_local"]["folds"])
    fig, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(14, 6), facecolor="#fbfaf7")
    fig.subplots_adjust(left=.18, right=.97, top=.79, bottom=.22, wspace=.12)
    colors = ("#276d73", "#9d5a40")
    rows = np.arange(len(regions) + 1)
    for ax, (key, title) in zip(axes, TITLES.items()):
        ax.set_facecolor("#fbfaf7")
        for i, cohort in enumerate((primary, reduced)):
            target = cohort["targets"][key]
            changes = [gain(target["folds"][name]) for name in regions] + [gain(target["north_holdout"])]
            ax.scatter(changes, rows + .10 * (2 * i - 1), color=colors[i], s=52,
                       edgecolor="#fbfaf7", linewidth=.7, zorder=3)
        ax.axvline(0, color="#363b3e", lw=1.1)
        ax.axhline(rows[-1] - .5, color="#b4a9a0", lw=.8, ls="--")
        ax.set_yticks(rows, [*regions, "Northern Eurasia test"])
        ax.set_ylim(rows[-1] + .55, -.55)
        ax.xaxis.grid(True, color="#ded9d3")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="both", length=0, labelsize=10)
        ax.set_title(title, fontsize=11, loc="left", fontweight="bold", pad=12)
        ax.set_xlabel("Reduction in held-out log loss", fontsize=10)
    markers = [Line2D([], [], marker="o", linestyle="none", color=color, markersize=7, label=label)
               for color, label in zip(colors, (f"All eligible records ({primary['n']})",
                                                f"Without large-town and city codes ({reduced['n']})"))]
    fig.text(.18, .946, "Does settlement scale improve predictions of political hierarchy?",
             fontsize=18, fontweight="bold")
    fig.text(.18, .89, "Compared with a model of group population, subsistence and mobility. Values to the right of zero improve prediction.",
             fontsize=10, color="#474340")
    fig.legend(handles=markers, loc="lower center", bbox_to_anchor=(.56, .055), ncol=2, frameon=False, fontsize=10)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=145, facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.source, args.output)
