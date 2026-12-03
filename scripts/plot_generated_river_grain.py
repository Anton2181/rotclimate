"""Show all six cereal supply scenarios in the paired climates."""
import argparse
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage_generated_river_grain import COLORS, DENSITY_LABELS, MODES, STATUS, scenarios


def plot(stage, target):
    data = stage / "atlases/earth_fit/data"
    receipt = json.loads((stage / "grain_supply_receipt.json").read_text())
    fig = plt.figure(figsize=(14, 12.5), layout="constrained", facecolor="white")
    grid = fig.add_gridspec(6, 3, width_ratios=(1, 1, .34))
    for row, (key, density, marketed, hours) in enumerate(scenarios()):
        notes = fig.add_subplot(grid[row, 2])
        notes.set_axis_off()
        notes.text(0, .96, DENSITY_LABELS[density], fontsize=11, weight="bold", va="top")
        notes.text(0, .81, f"{marketed:.1%} marketed · {hours:.0f} field hours", fontsize=9, va="top")
        for col, mode in enumerate(MODES):
            folder = data if mode == "raw" else data / "corrected"
            ax = fig.add_subplot(grid[row, col])
            with Image.open(folder / "grain_supply" / f"{key}.webp") as image:
                ax.imshow(image.convert("RGB"), interpolation="nearest")
            ax.set_axis_off()
            name = "Raw climate" if mode == "raw" else "Earth-corrected climate"
            if row == 0:
                ax.set_title(name, loc="left")
            book = receipt["climates"][mode]["scenarios"][key]
            fraction = book["world"]["share_of_rations"]
            suffix = book["outside_proposals"]["towns"][STATUS[2]]
            notes.text(0, .58 - .29 * col, name, fontsize=9, weight="bold", va="top")
            notes.text(0, .48 - .29 * col, f"{fraction:.2%} of town rations supplied\n"
                       f"{suffix} outside proposals short", fontsize=8.5, va="top")
    handles = [Patch(color=color, label=status) for status, color in zip(STATUS[:3], COLORS[:3])]
    handles += [Line2D([0], [0], color="#a3bdcc", label="Generated rivers"),
                Patch(color="#e4dfd4", label="Beyond cereal haul range")]
    fig.legend(handles=handles, ncol=5, frameon=False, loc="outside lower center", fontsize=9)
    fig.suptitle("Annual cereal supply across the Release 3 towns", size=18, weight="bold")
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=145, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("stage", type=Path)
    args.add_argument("output", type=Path)
    options = args.parse_args()
    plot(options.stage, options.output)
