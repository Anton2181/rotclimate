"""Export the fish input maps, alongside their fixed-parameter Earth results."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from PIL import Image

from stage_fish_shoreline_sensitivity import COLORS, DIRECTORY, SHARE_LABELS, SUPPLY_LABELS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
GROUPS = ("North American fit", "Other continents", "Northern North America")
CLIMATE_LABELS = {"both": "Both atlas climates", "raw": "Original climate", "corrected": "Corrected climate"}


def export(stage, receipt, earth, mode, output):
    data = stage / "atlases/earth_fit/data"
    folder = (data / "corrected" if mode == "corrected" else data) / DIRECTORY
    packet = receipt["climates"]["raw" if mode == "both" else mode]
    fig, axes = plt.subplots(2, 2, figsize=(14, 10.1), facecolor=PAPER)
    fig.subplots_adjust(left=.054, right=.95, top=.854, bottom=.207, wspace=.109, hspace=.29)
    fig.text(.054, .953, "Where does inland water boost the fish model?", color=INK, fontsize=25, weight="bold")
    fig.text(.054, .913, f"{CLIMATE_LABELS[mode]}  ·  The ocean-only case keeps the river and lake inputs",
             color=SUBTLE, fontsize=13)
    for ax, filename, title in zip(axes.flat, ("water", "ocean", "inland_effect"), (
        "Inherited input · distance to any water",
        "Sensitivity · distance to the ocean",
        "Share of inherited input from inland shores",
    )):
        file = f"{filename}.webp"
        with Image.open(verified(folder / file, packet["atlas_artifacts"][file])) as image:
            ax.imshow(image)
        ax.set_title(title, loc="left", color=INK, fontsize=13.3, pad=9)
        ax.set_axis_off()
    ax = axes[1, 1]
    ax.set_axis_off()
    ax.set_title("Earth comparison at the same coefficients", loc="left", color=INK, fontsize=13.3, pad=9)
    ax.text(0., .87, "Median absolute density error (log₁₀)", color=SUBTLE, fontsize=11, transform=ax.transAxes)
    ax.text(.57, .70, "Any water", color=SUBTLE, fontsize=10.4, transform=ax.transAxes)
    ax.text(.81, .70, "Ocean only", color=SUBTLE, fontsize=10.4, transform=ax.transAxes)
    for y, group in zip((.51, .33, .15), GROUPS):
        ax.text(0., y, group, color=INK, fontsize=11, transform=ax.transAxes)
        for x, key in ((.57, "nearest_water"), (.81, "ocean_only")):
            value = earth["scores"][key][group]["median_abs_log10_error"]
            ax.text(x, y, f"{value:.4f}", color=INK, fontsize=12, weight="bold", transform=ax.transAxes)
    ax.text(0., -.035, "Only 1 of 280 sites changed shore distance by more than 1 km.",
            color=SUBTLE, fontsize=10.4, transform=ax.transAxes)
    for position, title, labels in ((.046, "Upper maps · kg dry matter/km² of land/year", SUPPLY_LABELS),
                                    (.539, "Lower map · share of the inherited input", SHARE_LABELS)):
        handles = [Patch(color=color, label=label) for color, label in zip(COLORS, labels)]
        fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(position, .086), ncol=3, frameon=False,
                   title=title, alignment="left", fontsize=9.4, labelcolor=INK, columnspacing=.9, handlelength=1.)
    fig.text(.054, .046, "Dashed outline · former steppe target     Blue lines · generated rivers     Gray share · no input",
             color=SUBTLE, fontsize=10.5)
    fig.savefig(output, dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    packet = load(args.stage / "fish_shoreline_sensitivity_receipt.json")
    modes = ("both",) if packet["identical_climate_artifacts"] else ("corrected", "raw")
    for mode in modes:
        export(args.stage, packet, load(args.earth), mode, args.out / f"fish_shoreline_{mode}.png")
