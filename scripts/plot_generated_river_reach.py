"""Render the staged reach and trade maps with legends from the atlas catalog."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib.colors import LinearSegmentedColormap, Normalize
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
from PIL import Image


ATLAS_ROWS = (
    ("reach_control", None, "Effective control", "Modeled strength (%)"),
    ("reach_capital", None, "Days from the capital", "Mean travel time (days)"),
    ("reach_defacto", None, "De facto and de jure", "Modeled holders and painted claims\n0-day gap fill"),
    ("reach_towns", None, "Unmarked towns and tracks", "Base town placement scenario"),
    ("reach_trade", "routes", "Directed trade routes", "Relative modeled traffic"),
    ("reach_trade", "markets", "Market hinterlands", "Cheapest inward market\nColors identify territories"),
    ("reach_trade", "market_people", "People served", "Countryside population\nassigned to each market"),
)
DIAGNOSTIC_ROWS = (
    ("reach_control_winter", None, "Control in the hardest month", "Modeled strength (%)"),
    ("reach_months", None, "Months within a day", "Months per year"),
    ("reach_days", None, "Days beyond the roads", "Travel time (days)"),
    ("reach_sea", None, "Safe sailing season", "Months per year"),
    ("reach_cause", None, "What closes the roads", "Main cause in the hardest month"),
    ("reach_polities", None, "Who reaches where", "Nearest polity in modeled travel time"),
)
MARKET_CLAIMS_ROW = (
    ("reach_trade", "market_claims", "Markets and state claims", "From countryside to the market\nit reaches at the lowest cost"),
)
CEREAL_ROWS = (
    ("farm_cereal_work", "hours", "Listed cereal field work", "Hours per million net edible kcal"),
    ("farm_cereal_work", "land", "Cropped land required", "Hectares per million net edible kcal"),
    ("farm_cereal_work", "staff_10", "Harvest staffing · 10 days", "Reaping worker equivalents\n8 hours per day"),
    ("farm_cereal_work", "staff_20", "Harvest staffing · 20 days", "Reaping worker equivalents\n8 hours per day"),
    ("farm_cereal_work", "staff_30", "Harvest staffing · 30 days", "Reaping worker equivalents\n8 hours per day"),
    ("farm_cereal_calendars", None, "Calendar alternatives", "Tied optimal harvest boundaries"),
)


def layer_catalog(stage):
    data = stage / "atlases/earth_fit/data"
    meta = json.loads((data / "atlas.json").read_text())
    catalogs = [{layer["id"]: layer for layer in selected["layers"]}
                for selected in (meta, meta["corrected_climate"])]
    farm = data / "farm_work.json"
    if farm.exists():
        packets = json.loads(farm.read_text())["packets"]
        for layers, mode in zip(catalogs, ("raw", "corrected")):
            layers.update({layer["id"]: layer for layer in packets[mode]["layers"]})
    return data, catalogs


def plot(data, catalogs, rows, title, output):
    fig = plt.figure(figsize=(14, max(3.2, 2.25 * len(rows))), layout="constrained", facecolor="white")
    grid = fig.add_gridspec(len(rows), 3, width_ratios=(1, 1, .41))
    for row, (id, variant, label, description) in enumerate(rows):
        for column, layers in enumerate(catalogs):
            layer = layers[id]
            view = next(v for v in layer["variants"]["options"] if v["value"] == variant) if variant else layer
            panel = fig.add_subplot(grid[row, column])
            with Image.open(data / view["file"]) as image:
                panel.imshow(image.convert("RGB"), interpolation="nearest")
            panel.set_axis_off()
            if row == 0:
                panel.set_title(("Raw climate", "Earth-corrected climate")[column], fontsize=13, loc="left")
        layer = catalogs[0][id]
        view = next(v for v in layer["variants"]["options"] if v["value"] == variant) if variant else layer
        key = fig.add_subplot(grid[row, 2])
        key.set_axis_off()
        key.text(0, .95, label, fontsize=11, weight="bold", va="top")
        key.text(0, .80, description, fontsize=9, va="top")
        if layer["kind"] == "ramp":
            ramp = LinearSegmentedColormap.from_list(id, layer["stops"])
            scale = key.inset_axes([0, .49, .85, .075])
            limits = layer["vmin"], layer["vmax"]
            bar = fig.colorbar(plt.cm.ScalarMappable(Normalize(*limits), cmap=ramp), cax=scale,
                               orientation="horizontal", ticks=np.linspace(*limits, 5))
            bar.ax.tick_params(labelsize=8, length=2)
        elif variant != "markets":
            items = [Patch(color=item["color"], label=item["label"].split(" · ")[0]) for item in view["items"]]
            if id == "reach_towns":
                items[0].set_label("Suggested unmarked towns")
                items[-1].set_label("Ports (boxed)")
            if variant == "market_claims":
                for item, caption in zip(items, ("Within one named claim", "Between named claims",
                                                 "Claimed → outside", "Outside → claimed",
                                                 "Outside at both ends", "No modeled connection")):
                    item.set_label(caption)
            polity_key = id in ("reach_defacto", "reach_polities")
            key.legend(handles=items, loc="upper left", bbox_to_anchor=(0, .64), frameon=False,
                       borderaxespad=0, fontsize=7.6 if polity_key else 8.3, ncol=2 if polity_key else 1,
                       labelspacing=.24, columnspacing=.7, handlelength=1, handletextpad=.5)
    fig.suptitle(title, fontsize=18, weight="bold")
    fig.savefig(output, dpi=145, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--skip-cereal", action="store_true")
    args = parser.parse_args()
    data, catalogs = layer_catalog(args.stage)
    args.output.mkdir(parents=True, exist_ok=True)
    main_rows, diagnostic_rows = ATLAS_ROWS, DIAGNOSTIC_ROWS
    title = "Political reach and trade on generated rivers"
    if "market_claims" in {view["value"] for view in catalogs[0]["reach_trade"]["variants"]["options"]}:
        title = "Political reach and trade on the Release 3 towns"
        main_rows = tuple((id, variant, label, description) if id not in ("reach_control", "reach_towns") else
                          (id, variant, catalogs[0][id]["label"],
                           "Modeled access (%)" if id == "reach_control" else "Release 3 town placement")
                          for id, variant, label, description in main_rows)
        diagnostic_rows = (("reach_control_winter", None, "Access in the hardest month", "Modeled access (%)"),) + diagnostic_rows[1:]
        plot(data, catalogs, MARKET_CLAIMS_ROW, "Where market catchments cross state claims",
             args.output / "market_claims_map.png")
    plot(data, catalogs, main_rows, title, args.output / "reach_trade_maps.png")
    plot(data, catalogs, diagnostic_rows, "Travel and seasonal reach on generated rivers", args.output / "reach_travel_maps.png")
    if not args.skip_cereal and "farm_cereal_work" in catalogs[0]:
        plot(data, catalogs, CEREAL_ROWS, "Cereal field work and harvest calendars", args.output / "cereal_work_maps.png")
