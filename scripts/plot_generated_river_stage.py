"""Render the five map layers from the verified combined Earth-fit stage."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from PIL import Image


ROWS = (
    ("population_heartland_regions", "People per km² of land\n20 km blocks"),
    ("language_regional_richness", "Modeled languages per region\n2° Earth study scale"),
    ("forage_density_variability", "Variation in modeled\nannual density"),
    ("forage_lifeway", "Dominant modeled\nfood source"),
    ("pasture_growth_peak", "Season of strongest\nmodeled growth"),
)


def render(stage, output):
    data = stage / "atlases/earth_fit/data"
    catalog = json.loads((data / "atlas.json").read_text())
    pasture = json.loads((data / "pasture.json").read_text())
    modes = {}
    for mode in ("raw", "corrected"):
        layers = {layer["id"]: layer for layer in catalog["layers"]}
        if mode == "corrected":
            layers.update({layer["id"]: layer for layer in catalog["corrected_climate"]["layers"]})
        layers.update({layer["id"]: layer for layer in pasture["packets"][mode]["layers"]})
        modes[mode] = layers

    fig = plt.figure(figsize=(14, 11.6), layout="constrained", facecolor="white")
    grid = fig.add_gridspec(len(ROWS), 3, width_ratios=(1, 1, .41))
    for index, (id, description) in enumerate(ROWS):
        layer = modes["raw"][id]
        shared = layer["file"] == modes["corrected"][id]["file"]
        row_axes = ([(grid[index, :2], "corrected")] if shared else
                    [(grid[index, 0], "raw"), (grid[index, 1], "corrected")])
        for slot, mode in row_axes:
            axis = fig.add_subplot(slot)
            with Image.open(data / modes[mode][id]["file"]) as source:
                axis.imshow(source.convert("RGB"), interpolation="nearest")
            axis.set_axis_off()
            if index == 0:
                axis.set_title("Raw climate" if mode == "raw" else "Earth-corrected climate",
                               fontsize=13, loc="left")
            if shared:
                axis.set_title("Earth-corrected scenario in both climate views", fontsize=11, loc="center")
        key = fig.add_subplot(grid[index, 2])
        key.set_axis_off()
        key.text(0, .96, layer["label"], fontsize=11, weight="bold", va="top")
        key.text(0, .81, description, fontsize=9, va="top")
        legend = [Patch(color=item["color"], label=item["label"].split(" · ")[0]) for item in layer["items"]]
        key.legend(handles=legend, loc="upper left", bbox_to_anchor=(0, .64), frameon=False,
                   borderaxespad=0, fontsize=8.5, handlelength=1, handletextpad=.6, labelspacing=.24)
    fig.suptitle("Earth-fit atlas layers built with generated rivers", fontsize=18, weight="bold")
    fig.savefig(output, dpi=155, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("output", type=Path)
    command = parser.parse_args()
    render(command.stage, command.output)
