"""Export the three staged seasonal-contact maps and peer access curves."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from PIL import Image

from stage_seasonal_town_contact import COLORS, DIRECTORY, GROUPS, LABELS, VARIANTS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
GROUP_COLORS = ("#17756a", "#a54f55")
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}


def export(stage, receipt, output, mode):
    data = stage / "atlases/earth_fit/data"
    folder = (data if mode == "raw" else data / "corrected") / DIRECTORY
    packet = receipt["climates"][mode]
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.7), facecolor=PAPER)
    fig.subplots_adjust(left=.053, right=.955, top=.86, bottom=.21, wspace=.117, hspace=.30)
    fig.text(.053, .954, "Which towns can keep seasonal contact?", fontsize=26, weight="bold", color=INK)
    fig.text(.053, .913, f"{CLIMATES[mode]}  ·  Each map allows four travel days in each direction",
             fontsize=13, color=SUBTLE)
    for ax, (key, label) in zip(axes.flat, VARIANTS.items()):
        name = f"{key}.webp"
        with Image.open(verified(folder / name, packet["atlas_artifacts"][name])) as image:
            ax.imshow(image)
        ax.set_axis_off()
        ax.set_title(label, loc="left", color=INK, fontsize=14, pad=9)
    ax = axes[1, 1]
    ax.set_facecolor(PAPER)
    ax.set_title("Matched towns able to reach at least three peers", loc="left", color=INK, fontsize=13.2, pad=9)
    days = receipt["budgets_days_each_way"]
    for group, color in zip(GROUPS, GROUP_COLORS):
        record = packet["summary"][group]
        for field, line in (("year_round_at_least_three", "--"), ("seasonal_at_least_three", "-")):
            values = [100 * record["budgets"][f"{day:g}"][field] / record["towns"] for day in days]
            ax.plot(days, values, line, color=color, linewidth=2.2, marker="o", markersize=3)
    ax.set(xlim=(1.9, 6.1), ylim=(0, 104), xticks=days, yticks=[0, 25, 50, 75, 100],
           yticklabels=["0%", "25%", "50%", "75%", "100%"], xlabel="Maximum travel days each way")
    ax.tick_params(colors=SUBTLE, length=0, pad=5)
    ax.yaxis.grid(color="#dcd6c8", lw=.8)
    ax.axvline(4, linewidth=.8, color="#a5a094")
    ax.spines[:].set_visible(False)
    legend = [Line2D([], [], color=c, linewidth=2, label=g) for g, c in zip(GROUPS, GROUP_COLORS)] + [
        Line2D([], [], color=INK, linewidth=2, linestyle=style, label=label)
        for style, label in (("--", "Every month"), ("-", "Best two months"))
    ]
    fig.legend(handles=legend, loc="lower left", bbox_to_anchor=(.51, .102), ncol=2, frameon=False,
               labelcolor=INK, fontsize=9.3, columnspacing=1.4)
    points = [Line2D([], [], marker="o", linestyle="none", markerfacecolor=c, markeredgecolor=c,
                     markersize=6, label=label) for c, label in zip(COLORS, LABELS)]
    fig.legend(handles=points, loc="lower left", bbox_to_anchor=(.045, .102), ncol=3, frameon=False,
               labelcolor=INK, fontsize=9.7, title="Peer towns shown on the maps", alignment="left",
               columnspacing=1.3)
    fig.text(.053, .056, "Dashed outline · former steppe target     Blue lines · generated rivers",
             color=SUBTLE, fontsize=10.3)
    fig.savefig(output, dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    receipt = load(args.stage / "seasonal_town_contact_receipt.json")
    args.out.mkdir(parents=True, exist_ok=True)
    for mode in CLIMATES:
        export(args.stage, receipt, args.out / f"seasonal_town_contact_{mode}.png", mode)
