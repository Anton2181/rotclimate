"""Export the staged satellite ice analogue maps and the Earth score comparison."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

from stage_satellite_lake_ice import COLORS, DIRECTORY, FREQUENCY_COLORS, FREQUENCY_LABELS, LABELS, UNSCORED, VIEWS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}
SERIES = ("All lakes", "Warm lakes", "Warm west", "Warm east")


def atlas_maps(stage, outfile):
    root = stage / "atlases/earth_fit/data"
    pack = load(stage / "satellite_lake_ice_receipt.json")
    keys = list(VIEWS) if pack["map_frequency"] else ["coverage"]
    fig, axes = plt.subplots(2, len(keys), squeeze=False, figsize=(16, 8.7), facecolor=PAPER)
    fig.subplots_adjust(left=.057, right=.965, top=.827, bottom=.205, wspace=.113, hspace=.23)
    fig.text(.057, .95, "Winter ice at the closest Earth lakes", color=INK, fontsize=26, weight="bold")
    fig.text(.057, .909, "Analogue frequencies from 22 satellite winters · Climate and lake size matched",
             color=SUBTLE, fontsize=13.2)
    for row, (climate, name) in enumerate(CLIMATES.items()):
        record = pack["climates"][climate]
        folder = (root / "corrected" if climate == "corrected" else root) / DIRECTORY
        axes[row, 0].set_ylabel(name, color=INK, fontsize=11, labelpad=11)
        for col, key in enumerate(keys):
            ax = axes[row, col]
            image = f"{key}.webp"
            with Image.open(verified(folder / image, record["atlas_artifacts"][image])) as view:
                ax.imshow(view)
            for frame in ax.spines.values():
                frame.set_visible(False)
            ax.set(xticks=[], yticks=[])
            if row == 0:
                ax.set_title(VIEWS[key], loc="left", color=INK, fontsize=14, pad=9)
        axes[row, 0].text(0., -.085, f"{record['lakes_in_reference_range']} of {record['lakes']} atlas lakes within range",
                          fontsize=10.4, transform=axes[row, 0].transAxes, color=SUBTLE)
    for position, title, labels, colors in (
        (.049, "Distance relative to the Earth reference range", LABELS, COLORS),
        (.554, "Share of satellite winters at the matched lakes", (*FREQUENCY_LABELS, "Lake outside range"),
         (*FREQUENCY_COLORS, UNSCORED)),
    ):
        if position > .5 and not pack["map_frequency"]:
            continue
        fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(colors, labels)],
                   loc="lower left", bbox_to_anchor=(position, .065), ncol=2, frameon=False,
                   title=title, alignment="left", fontsize=9.6, labelcolor=INK, columnspacing=1.3, handlelength=1.)
    fig.text(.057, .032, "Dashed outline · former steppe target     Blue lines · generated rivers", color=SUBTLE, fontsize=10.2)
    fig.savefig(outfile, dpi=150, facecolor=PAPER)
    plt.close(fig)


def earth_chart(earth, outfile):
    bench = load(earth)
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 6), facecolor=PAPER)
    fig.subplots_adjust(left=.078, right=.966, top=.74, bottom=.22, wspace=.265)
    fig.text(.078, .928, "Warmer lakes have a wider range of winter ice", color=INK, fontsize=25, weight="bold")
    fig.text(.078, .86, "LI-CCR satellite lake ice · 2002–2023 winter starts", color=SUBTLE, fontsize=13.1)
    values = bench["scores"]
    for ax in axes:
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=SUBTLE, length=0, pad=7, labelsize=10)
        ax.yaxis.grid(color="#ddd6ca", linewidth=.7, zorder=0)
    ax = axes[0]
    x = np.arange(len(SERIES))
    ticks = [f"{label}\n{values[label]['lakes']:,} lakes" for label in SERIES]
    ax.set_title("Observed ice status", loc="left", color=INK, fontsize=14, pad=11)
    bottom = np.zeros(len(x))
    for i, (color, label) in enumerate(zip(("#d2b88e", "#81ada7", "#416b86"), ("Ice-free", "Partial ice", "Complete ice"))):
        shares = [100 * values[g]["mean_frequency"][i] for g in SERIES]
        ax.bar(x, shares, bottom=bottom, color=color, label=label, width=.63, zorder=2)
        bottom += shares
    ax.set(xticks=x, xticklabels=ticks, ylim=(0, 100), yticks=(0, 25, 50, 75, 100),
           yticklabels=("0%", "25%", "50%", "75%", "100%"))
    ax.legend(loc="lower left", bbox_to_anchor=(-.01, -.335), ncol=3, frameon=False, labelcolor=INK, fontsize=9.7)
    ax = axes[1]
    ax.set_title("Error in geographic holdouts", loc="left", color=INK, fontsize=14, pad=11)
    bar_specs = (("prevalence", "#c5b39a", "Training frequency"),
                 ("air", "#6f8ea2", "Air temperature"),
                 ("air_and_area", "#3f7c72", "Air and lake area"))
    for (key, color, label), offset in zip(bar_specs, (-.235, 0., .235)):
        ax.bar(x + offset, [values[g]["brier"][key] for g in SERIES], color=color, label=label, width=.22, zorder=2)
    ax.set(xticks=x, xticklabels=ticks, ylim=(0, 1.18), ylabel="Multiclass Brier score")
    ax.legend(loc="lower left", bbox_to_anchor=(-.015, -.335), ncol=3, frameon=False, labelcolor=INK, fontsize=9.7)
    fig.text(.078, .036, "Warm lakes have a warmest monthly mean of at least 23°C. Lower error is better.",
             color=SUBTLE, fontsize=10.5)
    fig.savefig(outfile, dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    atlas_maps(args.stage, args.out / "satellite_lake_ice_maps.png")
    earth_chart(args.earth, args.out / "satellite_lake_ice_earth.png")
