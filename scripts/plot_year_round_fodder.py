"""Export the staged annual-forage shares in both climates."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from PIL import Image

from stage_year_round_fodder import COLORS, DIRECTORY, LABELS, SCENARIOS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
NORTH = "#19746b"
OTHER = "#93465e"
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}


def export(stage, receipt, output, mode):
    data = stage / "atlases/earth_fit/data"
    folder = (data if mode == "raw" else data / "corrected") / DIRECTORY
    packet = receipt["climates"][mode]
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.5), facecolor=PAPER)
    fig.subplots_adjust(left=.044, right=.956, top=.855, bottom=.172, wspace=.055, hspace=.16)
    fig.text(.044, .952, "How much forage can feed animals year-round?", fontsize=26, weight="bold", color=INK)
    fig.text(.044, .913, f"{CLIMATES[mode]}  ·  Share of annual local dry matter usable at a constant intake",
             fontsize=13.7, color=SUBTLE)
    for (key, (name, _)), ax in zip(SCENARIOS.items(), axes.flat):
        image = f"{key}.webp"
        with Image.open(verified(folder / image, packet["atlas_artifacts"][image])) as view:
            ax.imshow(view)
        ax.set_title(name, loc="left", fontsize=14, color=INK, pad=9)
        ax.set_axis_off()
    panel = axes[1, 1]
    panel.set_axis_off()
    panel.text(.015, .91, "Median feed share at matched town sites", fontsize=15, color=INK, weight="bold")
    for x, name, color in ((.60, "North", NORTH), (.79, "Elsewhere", OTHER)):
        panel.text(x, .73, name, fontsize=11, color=color, weight="bold")
    for y, (key, (_, days)) in zip((.56, .39, .22), SCENARIOS.items()):
        panel.text(.015, y, f"{days}-day mean-growth store" if days else "Fresh growth only", fontsize=11, color=INK)
        groups = (("Matched north", NORTH), ("Matched elsewhere", OTHER))
        for x, (group, color) in zip((.60, .79), groups):
            value = packet["summary"][group]["scenarios"][key]["median_share"]
            panel.text(x, y, f"{value:.1%}", fontsize=15.5, color=color, weight="bold")
    panel.text(.015, .06, "Stored feed loses 10% of dry matter if held a full year.", fontsize=10.4, color=SUBTLE)
    handles = [
        Line2D([], [], marker="s", linestyle="none", markerfacecolor=c, markeredgecolor=c, markersize=7, label=k)
        for c, k in zip((*COLORS, "#b9b5b4"), (*LABELS, "Undefined share"))
    ] + [
        Line2D([], [], color="#7899a6", linewidth=1.5, label="Generated rivers"),
        Line2D([], [], color="#534858", linestyle="--", label="Former steppe target"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .096), ncol=4,
               frameon=False, handletextpad=.3, columnspacing=1.35, fontsize=10.4, labelcolor=INK)
    fig.text(.044, .056, "Store size is expressed in days of mean growth. These scenarios use local new growth and stored surplus.",
             fontsize=10.5, color=SUBTLE)
    fig.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    receipt = load(args.stage / "year_round_fodder_receipt.json")
    for mode in CLIMATES:
        export(args.stage, receipt, args.out / f"year_round_fodder_{mode}.png", mode)
