"""Export the staged lake harvest views and budget in one board."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from PIL import Image

from stage_lake_harvest import COLORS, DIRECTORY, LABELS, RATES, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
REFERENCES = ("North American lake mean", "Finland 2024 inland reference", "European lake mean")


def export(stage, output):
    root = stage / "atlases/earth_fit/data" / DIRECTORY
    packet = load(stage / "lake_harvest_receipt.json")
    artifacts = packet["climates"]["raw"]["atlas_artifacts"]
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.9), facecolor=PAPER)
    fig.subplots_adjust(left=.052, right=.95, top=.856, bottom=.185, wspace=.105, hspace=.31)
    fig.text(.052, .955, "How much could the mapped lakes provide?", color=INK, fontsize=26, weight="bold")
    fig.text(.052, .913, "Both climates · Three Earth catch rates applied to the same lakes and shore access",
             color=SUBTLE, fontsize=13)
    for ax, (key, (rate, _)), reference in zip(axes.flat, RATES.items(), REFERENCES):
        image = f"{key}.webp"
        with Image.open(verified(root / image, artifacts[image])) as view:
            ax.imshow(view)
        ax.set_title(f"{rate:g} kg/ha of water/year · {reference}", loc="left", color=INK, fontsize=12.8, pad=9)
        ax.set_axis_off()
    ax = axes[1, 1]
    ax.set_axis_off()
    ax.set_title("Lake catch allocated to nearby shores", loc="left", color=INK, fontsize=13.8, pad=9)
    ax.text(0., .86, "Modeled annual totals · tonnes of whole fish", color=SUBTLE, fontsize=11, transform=ax.transAxes)
    for x, title in ((0., "Reference rate"), (.52, "All shores"), (.76, "Former steppe")):
        ax.text(x, .68, title, color=SUBTLE, fontsize=10.4, transform=ax.transAxes)
    for y, (key, (rate, _)) in zip((.51, .36, .21), RATES.items()):
        record = packet["scenarios"][key]
        ax.text(0., y, f"{rate:g} kg/ha/year", color=INK, fontsize=11.2, transform=ax.transAxes)
        for x, key in ((.52, "allocated_kg_year"), (.76, "allocated_to_former_steppe_target_kg_year")):
            ax.text(x, y, f"{record[key] / 1000:,.0f}", color=INK, fontsize=12, weight="bold", transform=ax.transAxes)
    ax.text(0., -.005, "Each source pixel contributes once within 25 km.", color=SUBTLE, fontsize=10.6,
            transform=ax.transAxes)
    handles = [Patch(color=color, label=label) for color, label in zip(COLORS, LABELS)]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.046, .087), ncol=6, frameon=False,
               title="Allocated catch · kg wet weight per km² of land/year", alignment="left",
               fontsize=9.7, labelcolor=INK, columnspacing=1.2, handlelength=1.)
    fig.text(.052, .048, "Dashed outline · former steppe target     Blue lines · generated rivers", color=SUBTLE, fontsize=10.4)
    fig.savefig(output, dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    export(args.stage, args.out)
