"""Export the fish catch calendar and seasonal storage maps together."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

from stage_seasonal_lake_catch import COLORS, DIRECTORY, VARIANTS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"


def export(stage, output):
    root = stage / "atlases/earth_fit/data"
    r = load(stage / "seasonal_lake_catch_receipt.json")
    fig, axes = plt.subplots(2, 3, figsize=(16, 8.6), facecolor=PAPER)
    fig.subplots_adjust(left=.058, right=.965, top=.842, bottom=.229, wspace=.135, hspace=.325)
    fig.text(.058, .946, "How much lake catch needs to be stored?", color=INK, fontsize=26, weight="bold")
    fig.text(.058, .903, "Peak stock for an even fish ration · Finnish catch timing and a freezing-air sensitivity",
             color=SUBTLE, fontsize=13.2)
    for ax, climate, key, title in (
        (axes[0, 0], "raw", "recorded", "Finnish timing · both climates"),
        (axes[0, 1], "corrected", "freezing", "Freezing-air case · corrected"),
        (axes[0, 2], "corrected", "fraction", "Stored share · corrected"),
        (axes[1, 1], "raw", "freezing", "Freezing-air case · original"),
        (axes[1, 2], "raw", "fraction", "Stored share · original"),
    ):
        base = root if climate == "raw" else root / "corrected"
        image = f"{key}.webp"
        with Image.open(verified(base / DIRECTORY / image, r["climates"][climate]["atlas_artifacts"][image])) as view:
            ax.imshow(view)
        ax.set_axis_off()
        ax.set_title(title, loc="left", color=INK, fontsize=13.6, pad=9)
    ax = axes[1, 0]
    ax.set_facecolor(PAPER)
    ax.set_title("Recorded inland catch in Finland", loc="left", color=INK, fontsize=13.6, pad=9)
    months = np.arange(1, 13)
    series = (
        ("all", "reference_profile", "#2c7d76", "-", "All fish · 2016–20"),
        ("all", "holdout_mean_profile", "#2c7d76", "--", "All fish · 2021–25"),
        ("burbot", "holdout_mean_profile", "#ab6354", "-", "Burbot · 2021–25"),
    )
    for species, key, color, line, label in series:
        ax.plot(months, np.asarray(r["calendar"][species][key]) * 100., line, color=color, lw=1.9, label=label)
    ax.set(xlim=(1, 12), ylim=(0, 40), xticks=(1, 3, 5, 7, 9, 11),
           xticklabels=("Jan", "Mar", "May", "Jul", "Sep", "Nov"), yticks=(0, 10, 20, 30, 40),
           yticklabels=("0%", "10%", "20%", "30%", "40%"))
    ax.tick_params(colors=SUBTLE, length=0, pad=5, labelsize=9.4)
    ax.yaxis.grid(color="#ddd6ca", linewidth=.7)
    ax.spines[:].set_visible(False)
    ax.legend(loc="upper right", fontsize=8.5, labelcolor=INK, frameon=False)
    for x, mode, title in ((.049, "recorded", "Minimum stock · kg of whole-fish equivalent per km² of land"),
                           (.588, "fraction", "Minimum stock · share of the annual catch")):
        items = [Patch(color=color, label=label) for color, label in zip(COLORS, VARIANTS[mode][2])]
        fig.legend(handles=items, loc="lower left", bbox_to_anchor=(x, .085), ncol=3, frameon=False,
                   title=title, alignment="left", fontsize=9.6, labelcolor=INK, columnspacing=1.3, handlelength=1.)
    fig.text(.058, .045,
             "Dashed outline · former steppe target     Blue lines · generated rivers     Gray land · no allocated lake catch",
             color=SUBTLE, fontsize=10.4)
    fig.savefig(output, dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    export(args.stage, args.out)
