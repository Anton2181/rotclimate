"""Export the staged standing forage and hay comparisons for both climates."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from PIL import Image

from stage_standing_winter_forage import COLORS, DIRECTORY, LABELS, SCENARIOS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}


def export(stage, receipt, output, mode):
    data = stage / "atlases/earth_fit/data"
    folder = (data if mode == "raw" else data / "corrected") / DIRECTORY
    packet = receipt["climates"][mode]
    fig, axes = plt.subplots(3, 2, figsize=(14, 12.5), facecolor=PAPER)
    fig.subplots_adjust(left=.044, right=.956, top=.877, bottom=.143, wspace=.044, hspace=.23)
    fig.text(.044, .953, "Can standing forage replace winter hay?", fontsize=26, weight="bold", color=INK)
    fig.text(.044, .920, f"{CLIMATES[mode]}  ·  Months short of the fixed dry-matter intake",
             fontsize=13.7, color=SUBTLE)
    for (key, (name, _, _)), ax in zip(SCENARIOS.items(), axes.flat):
        image = f"{key}.webp"
        with Image.open(verified(folder / image, packet["atlas_artifacts"][image])) as view:
            ax.imshow(view)
        ax.set_title(name, loc="left", fontsize=13.7, color=INK, pad=23)
        north, elsewhere = (packet["summary"][group]["scenarios"][key] for group in
                            ("Matched north", "Matched elsewhere"))
        ax.text(0, 1.035, f"Fully fed year-round · {north['fully_supplied'] / north['scored']:.1%} north / "
                f"{elsewhere['fully_supplied'] / elsewhere['scored']:.1%} matched elsewhere",
                transform=ax.transAxes, fontsize=9.6, color=SUBTLE)
        ax.set_axis_off()
    handles = [
        Line2D([], [], marker="s", linestyle="none", markerfacecolor=c, markeredgecolor=c, markersize=7, label=k)
        for c, k in zip((*COLORS, "#b9b5b4"), (*LABELS, "Undefined feed scenario"))
    ] + [
        Line2D([], [], color="#7899a6", linewidth=1.5, label="Generated rivers"),
        Line2D([], [], color="#534858", linestyle="--", label="Former steppe target"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .078), ncol=4, frameon=False,
               handletextpad=.3, columnspacing=1.35, fontsize=10.4, labelcolor=INK)
    fig.text(.044, .045,
             "Test intake is half the annual forage. A snow closure is a stress test in the snowiest bin where snow-water reaches 25 mm.",
             fontsize=10.3, color=SUBTLE)
    fig.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    receipt = load(args.stage / "standing_winter_forage_receipt.json")
    for mode in CLIMATES:
        export(args.stage, receipt, args.out / f"standing_winter_forage_{mode}.png", mode)
