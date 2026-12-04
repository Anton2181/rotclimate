"""Export the staged satellite duration maps and their Earth benchmark."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

from earth_satellite_lake_ice_windows import METRICS, MONTHS
from plot_satellite_lake_ice import CLIMATES, INK, PAPER, SUBTLE
from stage_satellite_lake_ice_windows import COLORS, LAYER, UNSCORED, bands, load, verified


def maps(stage, outfile):
    root = stage / "atlases/earth_fit/data"
    receipt = load(stage / f"{LAYER}_receipt.json")
    keys = receipt["passed"]["annual"]
    fig, axes = plt.subplots(2, len(keys), squeeze=False, figsize=(13.6, 8.7), facecolor=PAPER)
    fig.subplots_adjust(left=.081, right=.965, top=.831, bottom=.197, wspace=.105, hspace=.255)
    fig.text(.08, .951, "How long lake ice lasts at the closest Earth lakes", color=INK, fontsize=24, weight="bold")
    fig.text(.08, .909, "Mean span per winter · 22 satellite winters matched by lake size and shoreline air temperature",
             color=SUBTLE, fontsize=12.4)
    for row, (climate, name) in enumerate(CLIMATES.items()):
        record = receipt["climates"][climate]
        folder = (root / "corrected" if climate == "corrected" else root) / LAYER
        axes[row, 0].set_ylabel(name, color=INK, fontsize=11, labelpad=10)
        for column, key in enumerate(keys):
            ax = axes[row, column]
            image = f"{key}.webp"
            with Image.open(verified(folder / image, record["atlas_artifacts"][image])) as view:
                ax.imshow(view)
            ax.spines[:].set_visible(False)
            ax.set(xticks=[], yticks=[])
            if row == 0:
                ax.set_title(METRICS[key], loc="left", color=INK, fontsize=15, pad=9)
    for column, key in enumerate(keys):
        left = axes[-1, column].get_position().x0
        labels = [*bands(key), "Outside Earth range"]
        fig.legend(handles=[Patch(color=c, label=l) for c, l in zip((*COLORS, UNSCORED), labels)],
                   loc="lower left", bbox_to_anchor=(left - .007, .071), ncol=3, frameon=False,
                   title=f"{METRICS[key]} · days", alignment="left", fontsize=9.6, labelcolor=INK,
                   columnspacing=1.16, handlelength=1.)
    fig.text(.08, .035, "Dashed outline · former steppe target     Blue lines · generated rivers", color=SUBTLE, fontsize=10.4)
    fig.savefig(outfile, dpi=145, facecolor=PAPER)
    plt.close(fig)


def benchmark(stage, earth, outfile):
    receipt = load(stage / f"{LAYER}_receipt.json")
    scores = load(verified(earth, receipt["calibration_sha256"]))["scores"]
    corrected = receipt["climates"]["corrected"]["areas"]["Former steppe target"]
    raw = receipt["climates"]["raw"]["areas"]["Former steppe target"]
    keys = receipt["passed"]["monthly"]
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 6), facecolor=PAPER)
    fig.subplots_adjust(left=.075, right=.963, top=.735, bottom=.21, wspace=.29)
    fig.text(.075, .924, "First-to-last ice spans are much longer than complete ice spans", color=INK, fontsize=22,
             weight="bold")
    fig.text(.075, .857, "LI-CCR geographic holdouts and the Earth calendars of covered northern atlas lakes",
             color=SUBTLE, fontsize=12.5)
    for ax in axes:
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=SUBTLE, length=0, pad=7, labelsize=10)
        ax.yaxis.grid(color="#ddd6ca", linewidth=.7, zorder=0)
    ax = axes[0]
    ax.set_title("Held-out error at warm Earth lakes", loc="left", fontsize=14, color=INK, pad=11)
    series = [(metric, group) for metric in METRICS for group in ("Warm west", "Warm east")]
    x = np.arange(len(series))
    for offset, key, color, label in ((-.17, "training_mean", "#cab79d", "Training mean"),
                                      (.17, "analogues", "#3e7d77", "Closest Earth lakes")):
        ax.bar(x + offset, [scores[g]["annual"][key][m] for m, g in series], width=.31, color=color, label=label, zorder=3)
    xticklabels = [f"{'First-to-last' if m == 'any_ice' else 'Complete'}\n{g.removeprefix('Warm ')} · {scores[g]['lakes']} lakes"
                   for m, g in series]
    ax.set(xticks=x, xticklabels=xticklabels, ylabel="Mean absolute error, days per winter", ylim=(0, 140))
    ax.legend(loc="lower left", bbox_to_anchor=(-.015, -.34), ncol=2, frameon=False, labelcolor=INK, fontsize=9.8)
    ax = axes[1]
    ax.set_title("Earth calendars for northern lake analogues", loc="left", fontsize=14, color=INK, pad=11)
    for metric, color in zip(METRICS, ("#408480", "#474b78")):
        if metric not in keys:
            continue
        profiles = "earth_calendar_analogue_days"
        for region, linestyle, alpha in ((raw, "--", .70), (corrected, "-", 1.)):
            ax.plot(MONTHS, region[profiles][metric], color=color, linestyle=linestyle, alpha=alpha,
                    linewidth=2.3, marker="o" if linestyle == "-" else None, markersize=3.7,
                    label=METRICS[metric] if linestyle == "-" else None, zorder=3)
    ax.set(ylabel="Mean days of span in the month", ylim=(0, 20.5), yticks=(0, 5, 10, 15, 20))
    ax.legend(loc="lower left", bbox_to_anchor=(-.015, -.34), ncol=2, frameon=False, labelcolor=INK,
              fontsize=9.8, handlelength=1.6)
    fig.text(.075, .033, "Warm lakes have a warmest monthly mean ≥23°C.", color=SUBTLE, fontsize=9.9)
    share = corrected["covered_km2"] / corrected["lake_area_km2"]
    fig.text(.571, .033, f"Solid · corrected    Dashed · original    {corrected['covered_lakes']} lakes · {share:.0%} of northern lake area",
             color=SUBTLE, fontsize=9.9)
    fig.savefig(outfile, dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    maps(args.stage, args.out / "satellite_lake_ice_duration_maps.png")
    benchmark(args.stage, args.earth, args.out / "satellite_lake_ice_duration_earth.png")
