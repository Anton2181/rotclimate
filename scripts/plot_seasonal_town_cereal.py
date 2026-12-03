"""Export each climate's four seasonal town cereal maps as a single figure."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from PIL import Image

from stage_seasonal_town_cereal import COLORS, LABELS, MODELS, REGIONS, file_hash, load

BACKGROUND = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"


def export(stage, output, mode):
    receipt = load(stage / "seasonal_town_cereal_receipt.json")["climates"][mode]
    data = stage / "atlases/earth_fit/data"
    maps = (data if mode == "raw" else data / "corrected") / "seasonal_cereal"
    title = {"raw": "Original climate", "corrected": "Corrected climate"}[mode]
    figure, axes = plt.subplots(2, 2, figsize=(14, 9.2), facecolor=BACKGROUND)
    figure.subplots_adjust(left=.044, right=.956, top=.867, bottom=.17, wspace=.044, hspace=.14)
    figure.text(.045, .963, "Can towns bridge the gap between harvests?", fontsize=28, weight="bold", color=INK)
    figure.text(.045, .928, f"{title}  ·  Months in which modeled cereal falls short of town demand",
                fontsize=14, color=SUBTLE)
    for (key, (timing, days)), ax in zip(MODELS.items(), axes.flat):
        path = maps / f"{key}.webp"
        if file_hash(path) != receipt["atlas_artifacts"][path.name]:
            raise ValueError(f"{path} differs from its atlas receipt")
        with Image.open(path) as image:
            ax.imshow(image)
        ax.set_title(f"{timing}  /  {days}-day store", loc="left", fontsize=13.5, color=INK, pad=9)
        ax.set_axis_off()
    handles = [Line2D([], [], marker="o", linestyle="none", markersize=8, markerfacecolor=c,
                      markeredgecolor=c, label=l) for c, l in zip(COLORS, LABELS)]
    handles.append(Line2D([], [], color="#544753", linestyle="--", label="Former steppe target"))
    handles.append(Line2D([], [], color="#759ba9", label="Generated rivers"))
    figure.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .113), ncol=7,
                  frameon=False, labelcolor=INK, fontsize=11, columnspacing=1.5)
    north, other = (receipt["summary"][key] for key in REGIONS)
    days = [group["median_lossless_store_days"] for group in (north, other)]
    figure.text(.045, .077,
                f"Median ideal store among towns with enough annual cereal: {days[0]:.0f} days inside the outline, "
                f"{days[1]:.0f} outside.", fontsize=12, weight="bold", color=INK)
    figure.text(.045, .046,
                "Same annual freight in every panel. Harvest-timed imports arrive one month later. Stores lose 5% per year if continuously held.",
                fontsize=10.4, color=SUBTLE)
    figure.savefig(output, dpi=145, facecolor=BACKGROUND)
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for mode in ("corrected", "raw"):
        export(args.stage, args.out / f"seasonal_cereal_{mode}.png", mode)
