"""Export the town diagnostic scenarios and the matching and Earth comparisons."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

from earth_center_support import MODELS
from plot_satellite_lake_ice import CLIMATES, INK, PAPER, SUBTLE
from stage_center_support import (
    CONTACT, FOOD_COLORS, FOOD_LABELS, LAYER, PEER_LABELS, load, verified,
)


def maps(stage, mode, outfile):
    root = stage / "atlases/earth_fit/data"
    folder = (root / "corrected" if mode == "corrected" else root) / LAYER
    receipt = load(stage / f"{LAYER}_receipt.json")
    record = receipt["climates"][mode]
    fig, axes = plt.subplots(2, 2, figsize=(13.6, 8.6), facecolor=PAPER)
    fig.subplots_adjust(left=.085, right=.965, top=.827, bottom=.197, wspace=.105, hspace=.23)
    fig.text(.085, .947, f"Food and town contact · {CLIMATES[mode]}", color=INK, fontsize=25, weight="bold")
    fig.text(.085, .902, "Dot color shows the leanest month of cereal supply. Size shows separately reachable towns.",
             color=SUBTLE, fontsize=12.1)
    for row, store in enumerate((365, 90)):
        axes[row, 0].set_ylabel(f"{store}-day store", fontsize=11, color=INK, labelpad=11)
        for column, (key, label) in enumerate(CONTACT.items()):
            ax = axes[row, column]
            image = f"{key}_{store}.webp"
            with Image.open(verified(folder / image, record["atlas_artifacts"][image])) as view:
                ax.imshow(view)
            ax.spines[:].set_visible(False)
            ax.set(xticks=[], yticks=[])
            if row == 0:
                ax.set_title(label, loc="left", color=INK, fontsize=15, pad=9)
    fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(FOOD_COLORS, FOOD_LABELS)],
               loc="lower left", bbox_to_anchor=(.078, .080), ncol=3, frameon=False,
               title="Leanest-month cereal rations served", alignment="left", fontsize=10,
               labelcolor=INK, columnspacing=1.2, handlelength=1.)
    handles = [Line2D([], [], marker="o", markersize=m, markerfacecolor=INK, markeredgecolor=INK,
                      linestyle="none", label=l) for m, l in zip((3.5, 6, 8.5), PEER_LABELS)]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.544, .080), ncol=3, frameon=False,
               title="Other towns reachable within four days each way", alignment="left",
               fontsize=10, labelcolor=INK, columnspacing=1.2, handlelength=1.)
    fig.text(.085, .036, "Dashed outline · former steppe target     Blue lines · generated rivers", color=SUBTLE, fontsize=10.4)
    fig.savefig(outfile, dpi=145, facecolor=PAPER)
    plt.close(fig)


def benchmark(stage, earth, outfile):
    receipt = load(stage / f"{LAYER}_receipt.json")
    earth_scores = load(verified(earth, receipt["earth_check_sha256"]))["thresholds"]["4"]
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 6), facecolor=PAPER)
    fig.subplots_adjust(left=.075, right=.963, top=.738, bottom=.229, wspace=.3)
    fig.text(.075, .93, "More northern towns meet both criteria in the seasonal window", color=INK, fontsize=24,
             weight="bold")
    fig.text(.075, .86, "Modeled food and travel on the atlas · Historical evidence on roads and public food stores",
             color=SUBTLE, fontsize=12.1)
    for ax in axes:
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=SUBTLE, length=0, pad=7, labelsize=10)
        ax.yaxis.grid(color="#ddd6ca", linewidth=.7, zorder=0)
    ax = axes[0]
    ax.set_title("Towns with ≥90% of leanest-month rations and ≥3 peers", loc="left", color=INK, fontsize=12.5, pad=11)
    selected = [(mode, variant) for mode in ("raw", "corrected") for variant in ("annual_365", "seasonal_365")]
    positions = np.array([0., 1., 2.26, 3.26])
    for offset, area, color in ((-.17, "Matched north", "#3c817b"), (.17, "Matched elsewhere", "#bd8869")):
        values = []
        for mode, variant in selected:
            group = receipt["climates"][mode]["summary"]["groups"][area]
            values.append(100. * group["scenarios"][variant]["joint_counts"]["0.9"]["3"] / group["towns"])
        bars = ax.bar(positions + offset, values, width=.31, color=color, label=area, zorder=3)
        ax.bar_label(bars, labels=[f"{v:.0f}%" for v in values], padding=3, fontsize=9, color=INK)
    ax.set(xticks=positions, xticklabels=("Original\nEvery month", "Original\nBest two months",
                                         "Corrected\nEvery month", "Corrected\nBest two months"),
           ylabel="Share meeting both criteria", ylim=(0, 60), yticks=(0, 15, 30, 45, 60),
           yticklabels=("0%", "15%", "30%", "45%", "60%"))
    ax.legend(loc="lower left", bbox_to_anchor=(-.018, -.355), ncol=2, labelcolor=INK, frameon=False, fontsize=9.7)
    ax = axes[1]
    ax.set_title("Predicting four or more administrative levels on Earth", loc="left", color=INK, fontsize=12.5, pad=11)
    x = np.arange(len(earth_scores))
    for model, offset, color, label in zip(MODELS, (-.235, 0., .235), ("#c7b494", "#3c817b", "#756387"),
                                           ("Settlement scale", "+ Roads", "+ Roads and public stores")):
        values = [s["lower"]["aggregate"][model]["equal_region_weight"]["log_loss"] for s in earth_scores.values()]
        ax.bar(x + offset, values, width=.21, color=color, label=label, zorder=3)
    direct, inferred = [s["cases"] for s in earth_scores.values()]
    ax.set(xticks=x, xticklabels=(f"Direct records\n{direct} polities", f"With inferred records\n{inferred} polities"),
           ylabel="Mean regional log loss", ylim=(0, .45))
    ax.legend(loc="lower left", bbox_to_anchor=(-.02, -.355), ncol=3, labelcolor=INK, frameon=False,
              fontsize=9.5, handlelength=1.1, columnspacing=1.1)
    fig.text(.075, .035, "365-day store shown. No matched town met both criteria with a 90-day store.",
             color=SUBTLE, fontsize=9.5)
    fig.text(.572, .035, "Lower error is better. Each test holds out one macroregion.",
             color=SUBTLE, fontsize=9.5)
    fig.savefig(outfile, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for mode in CLIMATES:
        maps(args.stage, mode, args.out / f"town_food_contact_{mode}.png")
    benchmark(args.stage, args.earth, args.out / "town_food_contact_earth_and_atlas.png")
