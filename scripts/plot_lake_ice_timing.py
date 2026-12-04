"""Export lake-ice Earth scores and both atlas coverage maps together."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

from stage_lake_ice_timing import COLORS, DIRECTORY, LABELS, load, verified

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
CLIMATES = {"corrected": "Corrected climate", "raw": "Original climate"}
DATA_COLORS = ("#af6456", "#3f8286")


def export(stage, earth, output):
    root = stage / "atlases/earth_fit/data"
    receipt = load(stage / "lake_ice_timing_receipt.json")
    bench = load(earth)
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.5), facecolor=PAPER)
    fig.subplots_adjust(left=.066, right=.95, top=.86, bottom=.193, wspace=.15, hspace=.36)
    fig.text(.066, .951, "Do the atlas lakes have Earth ice analogues?", color=INK, fontsize=25, weight="bold")
    fig.text(.066, .909, "Both climates · 14 atlas lakes and 335 Earth sites with repeated ice dates",
             color=SUBTLE, fontsize=13.2)
    for ax, (mode, climate) in zip(axes[0], CLIMATES.items()):
        base = root / "corrected" if mode == "corrected" else root
        image = verified(base / DIRECTORY / "coverage.webp", receipt["climates"][mode]["atlas_artifacts"]["coverage.webp"])
        with Image.open(image) as view:
            ax.imshow(view)
        ax.set_axis_off()
        ax.set_title(climate, loc="left", color=INK, fontsize=13.6, pad=9)
    bars, climate_plot = axes[1]
    for ax in (bars, climate_plot):
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=SUBTLE, length=0, pad=5, labelsize=9.6)
        ax.yaxis.grid(color="#ddd6ca", linewidth=.7, zorder=0)
    bars.set_title("Earth prediction error on the 330 common sites", loc="left", color=INK, fontsize=13, pad=11)
    scores = bench["scores"]["Pooled"]["scores"]
    labels = ("Freeze-up", "Breakup", "Duration")
    x = np.arange(len(labels))
    for offset, (key, name, color) in zip((-.24, 0., .24), (
        ("monthly_air", "Monthly freezing air", "#bbb09b"),
        ("daily_air", "Interpolated daily air", "#718da0"),
        ("degree_days", "Degree-day delays", "#36766a"),
    )):
        v = scores[key]
        bars.bar(x + offset, [v["ice_on_mae_days"], v["ice_off_mae_days"], v["duration_mae_days"]],
                 width=.22, label=name, color=color, zorder=2)
    bars.set(xticks=x, xticklabels=labels, ylim=(0, 40), yticks=(0, 10, 20, 30, 40), ylabel="Mean absolute error (days)")
    bars.legend(loc="upper left", frameon=False, labelcolor=INK, fontsize=9.1, ncol=2)
    climate_plot.set_title("Summer air exceeds the Earth sample at every atlas lake", loc="left",
                           color=INK, fontsize=12.3, pad=11)
    with np.load(earth.with_suffix(".npz"), allow_pickle=False) as g:
        monthly = g["monthly_climate"]
    climate_plot.scatter(monthly.max(0), monthly.min(0), s=12, color="#8c9a8d", alpha=.56,
                         label="Earth lakes", zorder=2, linewidths=0)
    for symbol, color, (mode, climate) in zip(("o", "^"), DATA_COLORS, CLIMATES.items()):
        base = root / "corrected" if mode == "corrected" else root
        p = verified(base / DIRECTORY / "coverage.csv", receipt["climates"][mode]["atlas_artifacts"]["coverage.csv"])
        values = np.loadtxt(p, delimiter=",", skiprows=1, usecols=(5, 6))
        climate_plot.scatter(values[:, 1], values[:, 0], marker=symbol, s=28, color=color, label=climate,
                             edgecolors=PAPER, linewidths=.5, zorder=3)
    climate_plot.set(xlabel="Warmest monthly mean (°C)", ylabel="Coldest monthly mean (°C)", ylim=(-47, 15))
    climate_plot.legend(loc="lower right", frameon=False, labelcolor=INK, fontsize=8.7)
    fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(COLORS, LABELS)],
               loc="lower left", bbox_to_anchor=(.058, .057), ncol=3, frameon=False,
               title="Lake distance relative to the Earth climate coverage cutoff", alignment="left",
               fontsize=9.4, labelcolor=INK, columnspacing=1.5, handlelength=1.)
    fig.text(.066, .025, "Dashed outline · former steppe target     Blue lines · generated rivers", color=SUBTLE, fontsize=10)
    fig.savefig(output, dpi=150, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    export(args.stage, args.earth, args.out)
