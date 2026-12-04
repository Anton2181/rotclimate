"""Export the staged matched-catchment maps for both climates."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from PIL import Image

from match_northern_town_catchments import COLORS, LEGEND, SCENARIOS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"


def export(stage, output):
    receipt = load(stage / "matched_town_catchments.json")
    data = stage / "atlases/earth_fit/data"
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.8), facecolor=PAPER)
    fig.subplots_adjust(left=.044, right=.956, top=.856, bottom=.197, wspace=.044, hspace=.13)
    fig.text(.044, .953, "Do similar northern towns have smaller catchments?",
             fontsize=25, color=INK, weight="bold")
    fig.text(.044, .917, "Each northern town is paired with a similar generated town elsewhere.",
             fontsize=13.7, color=SUBTLE)
    counts = []
    corrected = {}
    for (mode, climate), plots in zip((("corrected", "Corrected"), ("raw", "Original")), axes):
        result = receipt["climates"][mode]
        design = result["designs"][receipt["rendered_design"]]
        counts.append(design["paired"])
        map_data = (data if mode == "raw" else data / "corrected") / "matched_catchments"
        for (scenario, title), ax in zip(SCENARIOS.items(), plots):
            name = f"{scenario}.webp"
            with Image.open(verified(map_data / name, result["atlas_artifacts"][name])) as image:
                ax.imshow(image)
            ax.set_title(f"{climate} climate  /  {title}", fontsize=13.4, loc="left", color=INK, pad=8)
            ax.set_axis_off()
            if mode == "corrected":
                metric = design["outcomes"][f"{scenario}_{receipt['rendered_days_each_way']}"]["people"]
                corrected[scenario] = (metric["north"]["p90"], metric["control"]["p90"])
    fig.text(.044, .156, "Reachable residents relative to the paired town · four days each way, all year",
             fontsize=11.6, color=INK, weight="bold")
    handles = [
        Line2D([], [], marker="o", linestyle="none", markerfacecolor=c, markeredgecolor=c, markersize=7, label=l)
        for c, l in zip(COLORS, LEGEND)
    ] + [
        Line2D([], [], marker="o", linestyle="none", markerfacecolor="none", markeredgecolor="#43413e",
               markersize=7, label="Comparison town"),
        Line2D([], [], color="#7899a6", linewidth=1.5, label="Generated rivers"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .113), ncol=7,
               frameon=False, handletextpad=.28, columnspacing=1.2, fontsize=11, labelcolor=INK)
    t, r = ((f"{v / 1000:.0f}k" for v in corrected[k]) for k in SCENARIOS)
    t_north, t_control = t
    r_north, r_control = r
    fig.text(.044, .080,
             f"Corrected climate, 90th percentile · Terrain {t_north} vs {t_control}  /  With roads {r_north} vs {r_control}",
             fontsize=11.5, weight="bold", color=INK)
    fig.text(.044, .051,
             f"Dashed outline marks the former steppe target. Matched pairs: {counts[0]} corrected, {counts[1]} original.",
             fontsize=10.4, color=SUBTLE)
    output.mkdir(parents=True, exist_ok=True)
    fig.savefig(output / "comparable_town_catchments.png", dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.stage, args.out)
