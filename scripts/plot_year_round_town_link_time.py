"""Export the reach curves and neighboring-town maps for both climates."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator
import numpy as np
from PIL import Image

from stage_year_round_town_link_time import COLORS, DIRECTORY, LABELS, NTH, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
NORTH = "#19746b"
OTHER = "#93465e"
GROUPS = {"Matched north": NORTH, "Matched elsewhere": OTHER}
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}


def export_curves(receipt, output):
    budget = receipt["budgets_days_each_way"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.7), facecolor=PAPER, sharey=True)
    fig.subplots_adjust(left=.078, right=.965, top=.756, bottom=.242, wspace=.135)
    fig.text(.044, .938, "How quickly does a town’s reach expand?", fontsize=28, weight="bold", color=INK)
    fig.text(.044, .892, "Matched towns in the former steppe area and elsewhere  ·  Same walking pace factor",
             fontsize=13.7, color=SUBTLE)
    for (mode, climate), ax in zip(CLIMATES.items(), axes):
        summary = receipt["climates"][mode]["summary"]
        ax.set_facecolor(PAPER)
        ax.set_title(climate, fontsize=15, color=INK, pad=10, loc="left")
        for group, color in GROUPS.items():
            curves = summary[group]["curve"]
            for field, style in (("median_people", "--"), ("p90_people", "-")):
                values = [curves[f"{d:g}"][field] for d in budget]
                ax.plot(budget, values, style, color=color, lw=2, marker="o", markersize=3)
        for day in (2, 4):
            ax.axvline(day, color="#a6a599", lw=.9, zorder=0)
        ax.grid(axis="y", color="#ddd5c8", lw=.8)
        ax.set_xticks(np.arange(1, 7))
        ax.set_xlim(.95, 6.08)
        ax.set_ylim(bottom=0)
        ax.yaxis.set_major_locator(MaxNLocator(6))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda n, _: f"{n / 1e3:g}k"))
        ax.tick_params(length=0, labelcolor=INK, labelsize=10, pad=6)
        ax.set_xlabel("Maximum days each way", color=INK, fontsize=10.6, labelpad=9)
        for spine in ax.spines.values():
            spine.set_visible(False)
    axes[0].set_ylabel("People within year-round reach", color=INK, fontsize=10.6, labelpad=9)
    handles = [
        Line2D([], [], color=NORTH, lw=2, label="Former steppe target"),
        Line2D([], [], color=OTHER, lw=2, label="Matched elsewhere"),
        Line2D([], [], color=INK, lw=2, linestyle="--", label="Median"),
        Line2D([], [], color=INK, lw=2, label="90th percentile"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .110), ncol=4, frameon=False,
               labelcolor=INK, fontsize=10.8, columnspacing=1.6)
    fig.text(.044, .069, "Every destination must permit a return trip to the same town in all twelve monthly snapshots.",
             fontsize=10.6, color=SUBTLE)
    fig.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(fig)


def export_maps(stage, receipt, output, mode):
    data = stage / "atlases/earth_fit/data"
    folder = (data if mode == "raw" else data / "corrected") / DIRECTORY
    packet = receipt["climates"][mode]
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.5), facecolor=PAPER)
    fig.subplots_adjust(left=.044, right=.956, top=.855, bottom=.17, wspace=.055, hspace=.16)
    fig.text(.044, .951, "How long to reach neighboring towns?", fontsize=27, weight="bold", color=INK)
    fig.text(.044, .913, f"{CLIMATES[mode]}  ·  Minimum days each way in every month",
             fontsize=13.7, color=SUBTLE)
    for n, ax in zip(NTH, axes.flat):
        name = f"neighbors_{n}.webp"
        with Image.open(verified(folder / name, packet["atlas_artifacts"][name])) as image:
            ax.imshow(image)
        ax.set_title("One other town" if n == 1 else f"{n} other towns",
                     loc="left", fontsize=14, color=INK, pad=9)
        ax.set_axis_off()
    panel = axes[1, 1]
    panel.set_axis_off()
    panel.text(.015, .91, "Share of matched towns reaching three peers", fontsize=15, color=INK, weight="bold")
    for x, name, color in ((.49, "North", NORTH), (.72, "Elsewhere", OTHER)):
        panel.text(x, .68, name, fontsize=12, color=color, weight="bold")
    for y, days in ((.48, 4), (.30, 6)):
        panel.text(.015, y, f"{days} days each way", fontsize=12, color=INK)
        for x, (group, color) in zip((.49, .72), GROUPS.items()):
            stats = packet["summary"][group]
            value = stats["threshold_town_counts"]["3"][str(days)] / stats["towns"]
            panel.text(x, y, f"{value:.0%}", fontsize=18, color=color, weight="bold")
    panel.text(.015, .10, "Each destination is a separate round trip.", fontsize=11, color=SUBTLE)
    handles = [
        Line2D([], [], marker="o", linestyle="none", markerfacecolor=c, markeredgecolor=c, markersize=7, label=k)
        for c, k in zip(COLORS, LABELS)
    ] + [
        Line2D([], [], color="#7899a6", linewidth=1.5, label="Generated rivers"),
        Line2D([], [], color="#544753", linestyle="--", label="Former steppe target"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .100), ncol=4,
               frameon=False, handletextpad=.3, columnspacing=1.3, fontsize=10.4, labelcolor=INK)
    fig.text(.044, .055, "Gray indicates no qualifying connection within the six-day range tested.",
             fontsize=10.6, color=SUBTLE)
    fig.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    receipt = load(args.stage / "year_round_town_link_time_receipt.json")
    export_curves(receipt, args.out / "reach_curves.png")
    for mode in CLIMATES:
        export_maps(args.stage, receipt, args.out / f"town_link_time_{mode}.png", mode)
