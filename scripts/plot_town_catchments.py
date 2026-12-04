"""Compare the two travel scenarios and two budgets in both atlas climates."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PIL import Image

MODES = ("raw", "corrected")
MODE_NAMES = ("Raw climate", "Earth-corrected climate")


def main(stage, out):
    data = stage / "atlases/earth_fit/data"
    receipt = json.loads((stage / "town_catchments_receipt.json").read_text())
    meta = json.loads((data / "atlas.json").read_text())
    modes = (meta, meta["corrected_climate"])
    layers = [next(x for x in m["layers"] if x["id"] == "town_year_round_catchments") for m in modes]
    fig = plt.figure(figsize=(14, 9.5), layout="constrained", facecolor="white")
    grid = fig.add_gridspec(5, 3, width_ratios=(1, 1, .40), height_ratios=(1, 1, 1, 1, .24))
    for row, option in enumerate(layers[0]["variants"]["options"]):
        labels = fig.add_subplot(grid[row, 2])
        labels.set_axis_off()
        title, budget = option["label"].split(" · ")
        labels.text(0, .97, title, size=11, weight="bold", va="top")
        labels.text(0, .83, budget, size=9, va="top")
        for column, mode in enumerate(MODES):
            ax = fig.add_subplot(grid[row, column])
            current = layers[column]["variants"]["options"][row]
            with Image.open(data / current["file"]) as image:
                ax.imshow(image.convert("RGB"), interpolation="nearest")
            ax.set_axis_off()
            if row == 0:
                ax.set_title(MODE_NAMES[column], loc="left")
            stats = receipt["climates"][mode]["summary"][option["value"]]
            north, other = (stats[key] for key in ("Former steppe target", "Other land"))
            y = .64 - .30 * column
            labels.text(0, y, MODE_NAMES[column], size=9, weight="bold", va="top")
            labels.text(0, y - .12,
                        f"Median  {north['median_people']:,.0f} / {other['median_people']:,.0f}\n"
                        f"90th pct.  {north['p90_people']:,.0f} / {other['p90_people']:,.0f}",
                        size=8.5, va="top")
        labels.text(0, .03, "Former steppe target / elsewhere", size=8, color="#4d4a47", va="bottom")
    handles = [Patch(color=v["color"], label=v["label"]) for v in layers[0]["items"][:6]]
    handles += [Line2D([0], [0], color="#5f514e", ls="--", label="Former steppe target"),
                Line2D([0], [0], color="#a3bdcc", label="Generated rivers")]
    key = fig.add_subplot(grid[-1, :])
    key.set_axis_off()
    key.legend(handles=handles, loc="center", ncol=4, frameon=False, fontsize=9)
    fig.suptitle("Residents within year-round round-trip reach of each town", fontsize=18, weight="bold")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=145, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    main(args.stage, args.out)
