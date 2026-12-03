"""Show the paired food-supported reach and staffing maps."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PIL import Image

VIEWS = ("central_roman", "central_low_market")
TITLES = ("39.2% marketed", "10% marketed")
MODES = ("raw", "corrected")
STAFF_COLORS = ("#226d62", "#7b5491", "#ba6a4b")


def plot(stage, target):
    data = stage / "atlases/earth_fit/data"
    receipt = json.loads((stage / "governance_receipt.json").read_text())
    actors = json.loads((stage / "output/generated_river_settlements/placed_raw_sites.json").read_text())["actors"]
    fig = plt.figure(figsize=(14, 9.5), layout="constrained", facecolor="white")
    grid = fig.add_gridspec(6, 3, width_ratios=(1, 1, .40), height_ratios=(1, 1, 1, 1, .13, .27))
    for row, (map_type, scenario) in enumerate((("reach", VIEWS[0]), ("reach", VIEWS[1]),
                                                ("staffing", VIEWS[0]), ("staffing", VIEWS[1]))):
        labels = fig.add_subplot(grid[row, 2])
        labels.set_axis_off()
        title = "State reach" if map_type == "reach" else "Town staffing"
        labels.text(0, .95, title, fontsize=12, weight="bold", va="top")
        labels.text(0, .78, TITLES[row % 2], fontsize=10, va="top")
        for column, mode in enumerate(MODES):
            folder = data if mode == "raw" else data / "corrected"
            ax = fig.add_subplot(grid[row, column])
            with Image.open(folder / "supply_governance" / f"{map_type}_{scenario}.webp") as image:
                ax.imshow(image.convert("RGB"), interpolation="nearest")
            ax.set_axis_off()
            name = "Raw climate" if mode == "raw" else "Earth-corrected climate"
            if row == 0:
                ax.set_title(name, loc="left")
            result = receipt["climates"][mode]["scenarios"][scenario]
            label = (f"{result['held_land_share']:.2%} of land held"
                     if map_type == "reach"
                     else f"{result['staffed_sites']:,} affiliated staffed sites\n"
                          f"{result['unaffiliated_at_staffing_threshold']:,} unaffiliated at threshold")
            y = .59 - .29 * column
            labels.text(0, y, name, fontsize=9, weight="bold", va="top")
            labels.text(0, y - .1, label, fontsize=9, va="top")
    markers = [Line2D([0], [0], color=c, marker="o", linestyle="none", markersize=6, label=label)
               for c, label in zip(STAFF_COLORS, ("Affiliated and staffed", "Unaffiliated at ration threshold",
                                                 "Below staffing ration level"))]
    markers += [Line2D([0], [0], color="#5c5550", ls="--", label="Painted claim"),
                Patch(facecolor="#ddcfbb", edgecolor="#817565", hatch="////", label="Limited administration")]
    polities = [Patch(color=a["color"], label=a["name"]) for a in actors]
    for row, handles, columns in ((4, markers, 5), (5, polities, 6)):
        key = fig.add_subplot(grid[row, :])
        key.set_axis_off()
        key.legend(handles=handles, loc="center", ncol=columns, frameon=False, fontsize=8.5)
    fig.suptitle("Food-supported town staffing and state reach", fontsize=18, weight="bold")
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=145, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.stage, args.output)
