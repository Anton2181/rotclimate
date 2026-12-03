"""Export each climate's four transport experiments as a map board."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from PIL import Image

from stage_settlement_derived_connectivity import BANDS, COLORS, MAP_DAYS, SCENARIOS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"


def catchment_board(stage, output, mode, *, receipt, directory, scenarios, title, footnote, show_tracks=False):
    data = stage / "atlases/earth_fit/data"
    maps = (data if mode == "raw" else data / "corrected") / directory
    climate = {"raw": "Original climate", "corrected": "Corrected climate"}[mode]
    figure, axes = plt.subplots(2, 2, figsize=(14, 9.5), facecolor=PAPER)
    figure.subplots_adjust(left=.044, right=.956, top=.855, bottom=.185, wspace=.044, hspace=.21)
    figure.text(.044, .952, title, fontsize=26, weight="bold", color=INK)
    figure.text(.044, .915, f"{climate}  ·  Residents reachable within {MAP_DAYS} days each way in every month",
                fontsize=13.7, color=SUBTLE)
    for (key, label), ax in zip(scenarios.items(), axes.flat):
        path = maps / f"{key}.webp"
        with Image.open(verified(path, receipt["atlas_artifacts"][path.name])) as image:
            ax.imshow(image)
        stats = receipt["summary"][f"{key}_{MAP_DAYS}"]
        north, elsewhere = (stats[group]["p90_people"] for group in ("Matched north", "Matched elsewhere"))
        ax.set_title(label, fontsize=14, loc="left", color=INK, pad=23)
        ax.text(0, 1.028, f"90th percentile among matched towns · {north / 1e3:.0f}k north / {elsewhere / 1e3:.0f}k elsewhere",
                transform=ax.transAxes, fontsize=9.6, color=SUBTLE)
        ax.set_axis_off()
    populations = [f"Under {BANDS[0] // 1000}k",
                   *(f"{lo // 1000}k to <{hi // 1000}k" for lo, hi in zip(BANDS, BANDS[1:])),
                   f"{BANDS[-1] // 1000}k or more"]
    town_key = [
        Line2D([], [], marker="o", linestyle="none", markerfacecolor=c, markeredgecolor=c, markersize=7, label=k)
        for c, k in zip(COLORS, populations)
    ]
    lines = [
        Line2D([], [], color="#7899a6", linewidth=1.5, label="Generated rivers"),
        Line2D([], [], color="#544753", linestyle="--", label="Former steppe target"),
    ]
    if show_tracks:
        lines.insert(1, Line2D([], [], color="#bd8c70", linewidth=1.6, label="Town-to-town tracks"))
    figure.legend(handles=town_key, loc="lower left", bbox_to_anchor=(.034, .109), ncol=6,
                  frameon=False, handletextpad=.3, columnspacing=1.2, fontsize=10.6, labelcolor=INK)
    figure.legend(handles=lines, loc="lower left", bbox_to_anchor=(.034, .068), ncol=3,
                  frameon=False, handletextpad=.4, columnspacing=1.7, fontsize=10.6, labelcolor=INK)
    figure.text(.044, .043, footnote, fontsize=10.3, color=SUBTLE)
    figure.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(figure)


def export(stage, output, mode):
    receipt = load(stage / "settlement_derived_connectivity_receipt.json")["climates"][mode]
    catchment_board(stage, output, mode, receipt=receipt, directory="settlement_connectivity",
                    scenarios=SCENARIOS, title="How much reach can towns build from local links?",
                    footnote=("All scenarios use the same towns. Population-based footpaths and town-to-town tracks "
                              "use no drawn roads or ferries."), show_tracks=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for climate_mode in ("corrected", "raw"):
        export(args.stage, args.out / f"settlement_connectivity_{climate_mode}.png", climate_mode)
