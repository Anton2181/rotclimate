"""Export the Earth mobility test and physical-analogue coverage maps."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
from PIL import Image

from earth_northern_mobility import CLASSES
from stage_earth_climate_analogue_coverage import COLORS, DIRECTORY, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
TEAL = "#218077"
ROSE = "#a45065"
GOLD = "#a5813e"
NAMES = ("Mobile, livestock majority", "Mobile, other subsistence", "Longer-lived, crop majority", "Other residence")
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}


def evidence_figure(fit, path):
    groups = ("pooled", "equal_region_weight", "northern_holdout")
    styles = [(TEAL, "o", "All held-out observations"), (GOLD, "^", "Equal region weight"), (ROSE, "D", "Northern Eurasia")]
    fig = plt.figure(figsize=(14, 7.6), facecolor=PAPER)
    fig.text(.044, .941, "Can climate analogues predict settlement patterns?", fontsize=26, weight="bold", color=INK)
    fig.text(.044, .890, f"D-PLACE and WorldClim  ·  {fit['audit']['retained']:,} dated cases across six held-out regions",
             fontsize=13.7, color=SUBTLE)
    fig.text(.044, .805, "Change in prediction error when using climate analogues", fontsize=14.5, color=INK, weight="bold")

    ax = fig.add_axes((.20, .280, .40, .421), facecolor=PAPER)
    y = np.arange(len(CLASSES))
    for j, (name, (color, marker, _)) in enumerate(zip(groups, styles)):
        scores = fit[name]
        diff = []
        for f in CLASSES:
            a = scores["analogue"]["classes"][f]
            b = scores["prevalence"]["classes"][f]
            diff.append(a["log_loss"] - b["log_loss"] if isinstance(a, dict) else a - b)
        ax.scatter(diff, y + .14 * (j - 1), color=color, marker=marker, s=56, zorder=3)
    ax.axvline(0, color="#6e766e", lw=1.1)
    ax.set_yticks(y, NAMES, color=INK, fontsize=11)
    ax.invert_yaxis()
    ax.set_xlim(-.115, .265)
    ax.set_xticks(np.arange(-.1, .251, .05))
    ax.tick_params(length=0, labelcolor=INK, labelsize=10, pad=5)
    ax.set_xlabel("Change in held-out log loss · lower is better", color=INK, fontsize=10.4, labelpad=10)
    ax.grid(axis="x", color="#ddd5c8", lw=.8)
    for spine in ax.spines.values():
        spine.set_visible(False)

    sample = fit["northern_holdout"]["analogue"]
    fig.text(.66, .805, "Recorded in northern Eurasia", fontsize=14.5, color=INK, weight="bold")
    fig.text(.66, .764, f"{sample['n']} held-out observations", fontsize=11.2, color=SUBTLE)
    for i, (name, label) in enumerate(zip(CLASSES, NAMES)):
        ypos = .675 - i * .108
        fig.text(.66, ypos, f"{sample['classes'][name]['positives']}", fontsize=23, weight="bold", color=INK)
        fig.text(.716, ypos + .007, label, fontsize=11.2, color=SUBTLE)

    handles = [
        Line2D([], [], linestyle="none", marker=marker, markerfacecolor=color, markeredgecolor=color, label=label)
        for color, marker, label in styles
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .135), ncol=3, frameon=False,
               labelcolor=INK, fontsize=10.7)
    fig.text(.044, .071, "A class must improve in all three comparisons to qualify for an atlas frequency map. None did.",
             fontsize=11.6, color=INK, weight="bold")
    fig.savefig(path, dpi=145, facecolor=PAPER)
    plt.close(fig)


def map_board(stage, receipt, path):
    data = stage / "atlases/earth_fit/data"
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.4), facecolor=PAPER)
    fig.subplots_adjust(left=.044, right=.955, top=.818, bottom=.229, wspace=.045)
    fig.text(.044, .935, "Where does Earth provide comparable climates?", fontsize=26, weight="bold", color=INK)
    fig.text(.044, .887, "Distance to the 24th Earth observation using temperature, rain and distance to a water edge",
             fontsize=13, color=SUBTLE)
    for (mode, climate), ax in zip(CLIMATES.items(), axes):
        folder = (data if mode == "raw" else data / "corrected") / DIRECTORY
        row = receipt["climates"][mode]
        with Image.open(verified(folder / "coverage.webp", row["atlas_artifacts"]["coverage.webp"])) as view:
            ax.imshow(view)
        ax.set_title(climate, fontsize=14.5, loc="left", color=INK, pad=21)
        n = row["summary"]["Former steppe target"]
        supported = n["supported_land_cells"] / n["land_cells"]
        ax.text(0, 1.036, f"{supported:.0%} of the former steppe area within the reference distance",
                transform=ax.transAxes, fontsize=10.2, color=SUBTLE)
        ax.set_axis_off()
    labels = ("Under ½", "½–under ¾", "¾–under 1", "1–under 1½", "1½ or more")
    handles = [
        Line2D([], [], marker="s", linestyle="none", markerfacecolor=c, markeredgecolor=c, label=l)
        for c, l in zip(COLORS, labels)
    ] + [
        Line2D([], [], color="#7899a6", lw=1.5, label="Generated rivers"),
        Line2D([], [], color="#443d49", linestyle="--", label="Former steppe target"),
    ]
    fig.text(.044, .195, "Distance relative to the Earth reference", fontsize=11.1, color=INK, weight="bold")
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .124), ncol=7,
               labelcolor=INK, frameon=False, handletextpad=.3, columnspacing=1.3, fontsize=10.4)
    fig.text(.044, .066, "1 is the 90th-percentile distance for Earth cases whose own geographic region was held out.",
             fontsize=10.5, color=SUBTLE)
    fig.savefig(path, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    fit = load(args.earth / "earth_mobility_results.json")
    maps = load(args.stage / "earth_climate_analogue_coverage_receipt.json")
    evidence_figure(fit, args.out / "earth_mobility_transfer.png")
    map_board(args.stage, maps, args.out / "earth_climate_coverage_maps.png")
