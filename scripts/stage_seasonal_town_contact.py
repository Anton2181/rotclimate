"""Stage town peers reachable year-round and in a recurring two-month window."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.sparse.csgraph import dijkstra

from stage_generated_river_governance import background, outline
from stage_year_round_town_link_time import (
    BUDGETS as YEARLY_BUDGETS, LIMIT, MODES, ROOT, climate_arrays, file_hash, forest_travel,
    input_receipt, inventory_arrays, load, month_graph, prepare_mode, relocate,
    verified, walking_world, write_json,
)

LAYER = DIRECTORY = "seasonal_town_contact"
BUDGETS = np.array([2., 3., 3.5, 4., 5., 6.])
DISPLAY_BUDGET = 4.
GROUPS = ("Matched north", "Matched elsewhere")
VARIANTS = {"year_round": "Every month", "best_two_months": "Best two consecutive months",
            "seasonal_gain": "Extra peers in the best window"}
COLORS = ("#dad5ce", "#dab780", "#cc8e5f", "#ae5f59", "#765c83", "#385977")
LABELS = ("0", "1–2", "3–4", "5–7", "8–11", "12 or more")
NOTE = (
    "Each peer town is a separate round trip with a budget of four travel days each way. "
    "Year-round peers must be reachable in every month. The seasonal view selects the best two consecutive "
    "months for each town. The same peer must be reachable in both months of that window. Routes may change. "
    "The extra peers view subtracts the year-round count from the seasonal count. "
    "The outline defines the comparison area. The CSV includes budgets of two to six days."
)


def sources(stage):
    data, meta, receipt = input_receipt(stage)
    winter = load(stage / "standing_winter_forage_receipt.json")
    path = stage / "year_round_town_link_time_receipt.json"
    link = load(path)
    if (winter["atlas_sha256"] != receipt["combined_atlas_sha256"]
            or any(x["river_network"] != receipt["generated_river_network"] for x in (winter, link))
            or receipt["year_round_town_link_time"] != {k: v["atlas_artifacts"] for k, v in link["climates"].items()}):
        raise ValueError("Use the paired standing-forage and year-round link stages")
    matches = load(verified(stage / "matched_town_catchments.json", link["sources_sha256"]["matches"]))
    return data, meta, receipt, link, matches, file_hash(path)


def monthly_trip_costs(prepared, nodes):
    world, st, climate = (prepared[k] for k in ("world", "statics", "climate"))
    costs = np.empty((12, len(nodes), len(nodes)))
    for month in range(12):
        graph, _ = month_graph(world, st, climate, month, prepared["ports"], prepared["river_places"])
        directed = np.empty((len(nodes), len(nodes)))
        for i, node in enumerate(nodes):
            directed[i] = dijkstra(graph, indices=int(node), limit=LIMIT)[nodes]
        costs[month] = np.maximum(directed, directed.T)
        np.fill_diagonal(costs[month], np.inf)
        print(f"Seasonal town contacts · month {month + 1}/12", flush=True)
    return costs


def contact_counts(costs, budgets):
    """Count common peers across one two-month window, including the year seam."""
    count_shape = (len(budgets), costs.shape[1])
    yearly, best, starts = (np.empty(count_shape, dtype=np.int32) for _ in range(3))
    for i, days in enumerate(budgets):
        reachable = costs <= days
        yearly[i] = reachable.all(axis=0).sum(axis=-1)
        windows = np.stack([(reachable[m] & reachable[(m + 1) % 12]).sum(axis=-1) for m in range(12)])
        starts[i] = windows.argmax(axis=0)
        best[i] = windows.max(axis=0)
    if np.any(best < yearly) or np.any(np.diff(yearly, axis=0) < 0) or np.any(np.diff(best, axis=0) < 0):
        raise ValueError("Seasonal contact counts must nest across windows and travel budgets")
    return dict(year_round=yearly, best_two_months=best, seasonal_gain=best - yearly,
                first_best_window_start=starts + 1)


def compute(stage, work, mode):
    _, _, receipt, link, _, source_hash = sources(stage)
    climate = link["climates"][mode]
    atlas, directory = prepare_mode(stage, work, mode, inventory_atlas_sha256=receipt["pre_reach_atlas_sha256"])
    ready = load(atlas / "inputs.json")
    for key in ("files", "river_network", "settlement_inventory"):
        if ready[key] != climate["inputs"][key]:
            raise ValueError(f"{mode} used different {key} from the earlier link calculation")
    if forest_travel():
        raise ValueError("Use the same walking terrain coefficients as the earlier link calculation")
    grid = verified(stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz", climate["fields_sha256"])
    with np.load(grid, allow_pickle=False) as old:
        land, north, nodes, previous_counts = (old[k] for k in ("land", "north", "nodes", "towns"))
    sites = load(directory / f"placed_{mode}_sites.json")["sites"]
    coords = [(site["row"], site["column"]) for site in sites]
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(np.asarray(coords).T, land.shape))
    placed, density, _, _ = inventory_arrays(directory / f"placed_{mode}_fields.npz", nodes)
    np.testing.assert_array_equal(placed, land)
    pace_book = load(verified(stage / "footpath_pace_sensitivity_receipt.json", link["sources_sha256"]["pace"]))
    pace = pace_book["climates"][mode]["reference_cost"]["variants"]["uniform"]["min_pace"]
    prepared = walking_world(atlas, land, density, coords)
    prepared["statics"] = dict(prepared["statics"], paths=np.full(land.shape, pace))
    counts = contact_counts(monthly_trip_costs(prepared, nodes), BUDGETS)
    np.testing.assert_array_equal(counts["year_round"], previous_counts[np.searchsorted(YEARLY_BUDGETS, BUDGETS)])
    output = atlas / "seasonal_town_contact.npz"
    np.savez_compressed(output, land=land, north=north, nodes=nodes, **counts)
    write_json(atlas / "seasonal_town_contact_receipt.json", dict(
        sources_link_sha256=source_hash, producer_sha256=file_hash(Path(__file__)),
        staged_input_atlas_sha256=ready["stage_atlas_sha256"], fields_sha256=file_hash(output),
        towns=len(nodes), verified_year_round_counts=len(nodes) * len(BUDGETS)))


def summaries(target, grid, sites, design):
    nodes, north = grid["nodes"], grid["north"]
    in_north = north.ravel()[nodes]
    a, b = np.asarray(design["pairs"], int).T
    if len(set(a)) != len(a) or len(set(b)) != len(b) or not (in_north[a].all() and (~in_north[b]).all()):
        raise ValueError("The previous pairs must be distinct towns on opposite sides of the reporting outline")
    np.testing.assert_array_equal(nodes, [site["node"] for site in sites])
    annual, seasonal, gain, first = (grid[k] for k in (*VARIANTS, "first_best_window_start"))
    partner = {**dict(zip(a, b)), **dict(zip(b, a))}
    with (target / "seasonal_town_contact.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("town_id", "name", "row", "column", "former_steppe_target", "matched_comparison_id",
                         *(f"{k}_at_{d:g}_days_each_way" for d in BUDGETS for k in
                           (*VARIANTS, "first_best_window_start_month"))))
        for i, site in enumerate(sites):
            writer.writerow((site["id"], site["name"], site["row"], site["column"], int(in_north[i]),
                             sites[partner[i]]["id"] if i in partner else "",
                             *(value for y, s, g, f in zip(annual[:, i], seasonal[:, i], gain[:, i], first[:, i])
                               for value in (y, s, g, f if s else ""))))
    summary = {}
    for name, entries in zip(GROUPS, (a, b)):
        summary[name] = dict(towns=len(entries), budgets={
            f"{d:g}": dict(year_round_at_least_three=int(np.sum(annual[i, entries] >= 3)),
                           seasonal_at_least_three=int(np.sum(seasonal[i, entries] >= 3)),
                           seasonal_gain_towns=int(np.sum(gain[i, entries] > 0)),
                           year_round_p90=float(np.quantile(annual[i, entries], .9)),
                           seasonal_p90=float(np.quantile(seasonal[i, entries], .9)))
            for i, d in enumerate(BUDGETS)
        })
    return summary


def maps(target, land, north, nodes, elevation, meta, grid):
    rgb, land_up, size = background(land, elevation, meta)
    region_up = np.asarray(Image.fromarray(north).resize(size, Image.Resampling.NEAREST))
    rgb[land_up] = .42 * rgb[land_up] + .58 * np.array([.96, .93, .86])
    rgb[region_up] = .72 * rgb[region_up] + .28 * np.array([.79, .76, .83])
    edge = ndi.binary_dilation(outline(north, land_up, size)) & land_up
    base = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
    draw = ImageDraw.Draw(base)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    draw.point(list(zip(x[dash], y[dash])), fill="#544753")
    rows, cols = np.unravel_index(nodes, land.shape)
    x = (cols + .5) * size[0] / land.shape[1]
    y = (rows + .5) * size[1] / land.shape[0]
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#544753", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    window = int(np.searchsorted(BUDGETS, DISPLAY_BUDGET))
    options = []
    for key, label in VARIANTS.items():
        image = base.copy()
        draw = ImageDraw.Draw(image)
        classes = np.searchsorted((1, 3, 5, 8, 12), grid[key][window], side="right")
        for cx, cy, color in zip(x, y, classes):
            r = 4.4
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=COLORS[color], outline="#faf6ea")
        image.save(target / f"{key}.webp", lossless=True)
        options.append(dict(value=key, label=label, file=f"{DIRECTORY}/{key}.webp", items=items, note=NOTE,
                            caption="Peer towns within four travel days each way"))
    default = options[1]
    return dict(id=LAYER, label="Seasonal town contacts", group="Administration", kind="categories",
                file=default["file"], items=items, note=NOTE, download=f"{DIRECTORY}/seasonal_town_contact.csv",
                variants=dict(label="Travel window", default=default["value"], options=options))


def build(stage, work, output):
    _, meta, prior, _, matches, source_hash = sources(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=prior["combined_atlas_sha256"], river_network=prior["generated_river_network"],
                   year_round_links_sha256=source_hash, budgets_days_each_way=BUDGETS.tolist(),
                   window_months=2, display_budget_days_each_way=DISPLAY_BUDGET, climates={})
    with TemporaryDirectory(prefix="seasonal-contact-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            packet = load(work / mode / "seasonal_town_contact_receipt.json")
            if (packet["staged_input_atlas_sha256"] != receipt["source_atlas_sha256"]
                    or packet["sources_link_sha256"] != source_hash):
                raise ValueError(f"{mode} seasonal contacts used different source data")
            raw = verified(work / mode / "seasonal_town_contact.npz", packet["fields_sha256"])
            target = folder / DIRECTORY
            target.mkdir()
            sites = load(stage / f"output/generated_river_settlements/placed_{mode}_sites.json")["sites"]
            with np.load(raw, allow_pickle=False) as grid:
                design = matches["climates"][mode]["designs"]["same_roster"]
                packet["summary"] = summaries(target, grid, sites, design)
                layer = maps(target, grid["land"], grid["north"], grid["nodes"],
                             climate_arrays(folder, selected)["elev"], meta, grid)
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            packet["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
            receipt["climates"][mode] = packet
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        prior["combined_atlas_sha256"] = receipt["atlas_sha256"]
        prior["seasonal_town_contact"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", prior)
        write_json(bundle / "seasonal_town_contact_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "seasonal_town_contact_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--mode", choices=MODES)
    action.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode:
        compute(args.stage.resolve(), args.work.resolve(), args.mode)
    else:
        build(args.stage.resolve(), args.work.resolve(), args.out.resolve())
