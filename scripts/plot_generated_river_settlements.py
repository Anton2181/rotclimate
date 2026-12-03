"""Render the verified Release 3 inventory for both climates and densities."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from PIL import Image


def plot(stage, out):
    data = stage / "atlases/earth_fit/data"
    receipt = json.loads((stage / "settlement_inventory_receipt.json").read_text())
    fig = plt.figure(figsize=(14, 6), facecolor="white", layout="constrained")
    grid = fig.add_gridspec(2, 3, width_ratios=(1, 1, .41))
    for row, (scenario, title, assumption) in enumerate((
        ("central", "Sliding density", "100–500 residents per hectare"),
        ("low", "Flat density", "100 residents per hectare"),
    )):
        key = fig.add_subplot(grid[row, 2])
        key.set_axis_off()
        key.text(0, .98, title, fontsize=14, weight="bold", va="top")
        key.text(0, .84, assumption, fontsize=10, va="top")
        for column, mode in enumerate(("raw", "corrected")):
            folder = data / ("corrected" if column else "") / "settlement_inventory"
            ax = fig.add_subplot(grid[row, column])
            with Image.open(folder / f"towns_{scenario}.webp") as map_image:
                ax.imshow(map_image.convert("RGB"), interpolation="nearest")
            ax.set_axis_off()
            label = "Earth-corrected" if column else "Raw"
            if row == 0:
                ax.set_title(label + " climate", fontsize=13, loc="left")
            packet = receipt["climates"][mode]
            residents = packet["residents"][scenario]
            count = residents["local_cereal"]["fully_supported_sites"]
            position = .66 - .29 * column
            key.text(0, position, label, fontsize=10, weight="bold", va="top")
            key.text(0, position - .095,
                     f"{residents['total']/1e6:.2f} million town residents\n"
                     f"{count:,} of {packet['sites']:,} towns meet annual local cereal demand",
                     fontsize=9, linespacing=1.35, va="top")
    fig.legend(handles=[
        Line2D([0], [0], marker="o", markersize=7, markerfacecolor="#647d96", markeredgecolor="#202020",
               linestyle="none", label="Marked settlement"),
        Line2D([0], [0], marker="o", markersize=7, markerfacecolor="#647d96", markeredgecolor="#ffffff",
               linestyle="none", label="Proposed town"),
        Line2D([0], [0], marker="o", markersize=6, markerfacecolor="#ffffff", markeredgecolor="#647d96",
               linestyle="none", label="White center · annual local cereal meets demand"),
        Patch(color="#a8382b", label="Main roads"),
        Patch(color="#8a7458", label="Minor tracks"),
    ], ncol=5, frameon=False, loc="outside lower center", fontsize=9)
    fig.suptitle("Release 3 settlement inventory on generated rivers", fontsize=18, weight="bold")
    fig.savefig(out, dpi=155, facecolor="white")
    plt.close(fig)


def plot_claims(stage, out):
    models = stage / "output/generated_river_settlements"
    meta = json.loads((stage / "atlases/earth_fit/data/atlas.json").read_text())
    height, width = meta["height"], meta["width"]
    segments = np.asarray(meta["rivers_sim"])
    line_coordinates = segments[:, :4].reshape(-1, 2, 2)
    colors = ("#d7e4f0", "#eee7da", "#cddcce")
    town_inside, town_outside = "#14605f", "#9d3e2d"
    fig, axes = plt.subplots(1, 2, figsize=(13, 4), layout="constrained", facecolor="white")
    for ax, (mode, label) in zip(axes, (("raw", "Raw climate"), ("corrected", "Earth-corrected climate"))):
        towns = json.loads((models / f"placed_{mode}_sites.json").read_text())["sites"]
        rows = np.array([s["row"] for s in towns])
        cols = np.array([s["column"] for s in towns])
        proposed = np.array([not s["marked"] for s in towns])
        with np.load(models / f"placed_{mode}_fields.npz", allow_pickle=False) as fields:
            land, named = fields["land"], fields["claimed"]
            locally_supported = fields["local_support_share_central"] >= 1
        inside = proposed & named[rows, cols]
        outside = proposed & ~inside
        background = np.where(named, 2, land.astype(int))
        ax.imshow(background, cmap=ListedColormap(colors), vmin=0, vmax=2, extent=(0, width, height, 0))
        ax.add_collection(LineCollection(line_coordinates, colors="#678caa", linewidths=.25, alpha=.36))
        x = (cols + .5) * width / land.shape[1]; y = (rows + .5) * height / land.shape[0]
        for selected, color in ((inside, town_inside), (outside, town_outside)):
            ax.scatter(x[selected], y[selected], s=7, c=color, edgecolors="none", zorder=3)
            meets_demand = selected & locally_supported
            ax.scatter(x[meets_demand], y[meets_demand], s=21, facecolors="none",
                       edgecolors=color, linewidths=.55, zorder=3)
        ax.set_title(f"{label} · {outside.sum():,} of {proposed.sum():,} proposals outside named claims", fontsize=11, loc="left")
        ax.set(xlim=(0, width), ylim=(height, 0))
        ax.set_axis_off()
    fig.legend(handles=[
        Patch(color=colors[2], label="Named state claims"),
        Patch(color=colors[1], label="Land outside named claims"),
        Line2D([0], [0], color="#678caa", linewidth=1.2, label="Generated rivers"),
        Line2D([0], [0], marker="o", linestyle="none", color=town_inside, markersize=4, label="Proposed inside"),
        Line2D([0], [0], marker="o", linestyle="none", color=town_outside, markersize=4, label="Proposed outside"),
        Line2D([0], [0], marker="o", linestyle="none", markerfacecolor="none", markeredgecolor="#404040",
               markersize=6, label="Meets annual local cereal demand"),
    ], ncol=3, loc="outside lower center", frameon=False, fontsize=9)
    fig.suptitle("Proposed town locations relative to named state claims", fontsize=17, weight="bold")
    fig.savefig(out, dpi=155, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--claims", type=Path, help="Draw the paired map of proposals and named claims")
    args = parser.parse_args()
    plot(args.stage, args.output)
    if args.claims:
        plot_claims(args.stage, args.claims)
