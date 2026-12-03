"""Show potential local service access and recorded replies in both climates."""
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


def plot(data, receipt, layers, rows, title, caption, target):
    fig = plt.figure(figsize=(14, 2.45 * len(rows) + .55), layout="constrained", facecolor="white")
    grid = fig.add_gridspec(len(rows) + 1, 3, width_ratios=(1, 1, .40), height_ratios=(*([1] * len(rows)), .2))
    for row, key in enumerate(rows):
        labels = fig.add_subplot(grid[row, 2])
        labels.set_axis_off()
        for column, mode in enumerate(MODES):
            ax = fig.add_subplot(grid[row, column])
            current = next(x for x in layers[mode]["variants"]["options"] if x["value"] == key)
            with Image.open(data / current["file"]) as image:
                ax.imshow(image.convert("RGB"), interpolation="nearest")
            ax.set_axis_off()
            if row == 0:
                ax.set_title(MODE_NAMES[column], loc="left")
            if column == 0:
                labels.text(0, .95, current["label"], fontsize=11, weight="bold", va="top")
            y = .73 - .31 * column
            labels.text(0, y, MODE_NAMES[column], fontsize=9, weight="bold", va="top")
            labels.text(0, y - .11, caption(receipt["climates"][mode], key), fontsize=9, va="top")
    legend = fig.add_subplot(grid[-1, :])
    legend.set_axis_off()
    entries = layers["raw"]["items"]
    handles = []
    for item in entries:
        color, label = item["color"], item["label"]
        if label.startswith("Dashed line"):
            handles.append(Line2D([0], [0], color=color, linestyle="--", label="Named state claim"))
        elif label.startswith("Outer ring"):
            handles.append(Line2D([0], [0], marker="o", markerfacecolor="none", markeredgecolor=color,
                                  linestyle="none", label="Provincial capital"))
        else:
            handles.append(Patch(color=color, label=label))
    legend.legend(handles=handles, loc="center", ncol=4, frameon=False, fontsize=8.5)
    fig.suptitle(title, fontsize=18, weight="bold")
    fig.savefig(target, dpi=145, facecolor="white")
    plt.close(fig)


def access_text(packet, key):
    r = packet["coverage"][key]["Outside named claims"]
    amount = r["additional_year_round"]
    return f"{amount / 1e6:.2f} million more people\nwith year-round access outside claims"


def replies_text(packet, key):
    result = packet["replies"][key]
    median = result["median_worst_days"]
    time = f"{median:.1f} days" if median is not None else "Disconnected"
    return f"Median worst month · {time}\n{result['reachable_all_months']} noncapital seats reachable all year"


def main(stage, out):
    receipt = json.loads((stage / "service_access_receipt.json").read_text())
    data = stage / "atlases/earth_fit/data"
    meta = json.loads((data / "atlas.json").read_text())
    maps = {"raw": meta, "corrected": meta["corrected_climate"]}
    out.mkdir(parents=True, exist_ok=True)
    for layer, rows, title, annotation, name in (
        ("administration_local_access", ("1", "2", "4"), "Potential seasonal access to local services",
         access_text, "local_service_access.png"),
        ("administration_recorded_replies", ("local", "imperial"), "Travel through the recorded administrative hierarchy",
         replies_text, "recorded_administrative_replies.png"),
    ):
        layers = {mode: next(x for x in maps[mode]["layers"] if x["id"] == layer) for mode in MODES}
        plot(data, receipt, layers, rows, title, annotation, out / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    main(args.stage, args.out)
