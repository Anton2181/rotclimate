"""Measure travel-time curves and time to neighboring towns in all months."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from harvest.export import climate_arrays
from local_benchmark_protocol import file_hash, write_json
from polity.administrative_hierarchy import month_graph
from polity.forest_travel import enabled as forest_travel
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load, prepare_mode
from stage_seasonal_town_cereal import verified
from stage_settlement_derived_connectivity import inventory_arrays, walking_world
from stage_town_catchments import REGIONS

LAYER = "town_year_round_link_time"
DIRECTORY = "town_link_time"
LIMIT = 6.
BUDGETS = np.arange(1., LIMIT + .1, .5)
NTH = (1, 3, 5)
BANDS = (2., 3., 4., 5.)
COLORS = ("#1e6d6c", "#529484", "#b2a568", "#c88353", "#a14f54", "#b9b5b4")
LABELS = ("Under 2 days", "2–under 3 days", "3–under 4 days", "4–under 5 days", "5–6 days", "Beyond 6 days")
NOTE = (
    "Town dots show the shortest per-leg travel budget that reaches the selected number of other towns "
    "and allows a return from each of those same towns in every month. Each neighbor is a separate trip. "
    "Weather, slope and generated waterways change travel costs. The walking pace factor is uniform on land. "
    "Gray dots need more than six days per leg or lack a qualifying connection. The former steppe outline "
    "is used only for reporting. The CSV gives the underlying trip times and the number of people and towns "
    "reachable over the full range of budgets."
)


def validated_stage(stage):
    _, meta, previous = input_receipt(stage)
    paths = {name: stage / file for name, file in {
        "pace": "footpath_pace_sensitivity_receipt.json",
        "connectivity": "settlement_derived_connectivity_receipt.json",
        "matches": "matched_town_catchments.json",
    }.items()}
    pace, connectivity, matches = (load(paths[key]) for key in ("pace", "connectivity", "matches"))
    river = previous["generated_river_network"]
    if (pace["atlas_sha256"] != previous["combined_atlas_sha256"]
            or any(packet["river_network"] != river for packet in (pace, connectivity, matches))
            or pace["source_connectivity_sha256"] != file_hash(paths["connectivity"])
            or connectivity["match_receipt_sha256"] != file_hash(paths["matches"])):
        raise ValueError("Use the paired footpath pace stage with its original matching receipt")
    return meta, previous, pace, matches, {key: file_hash(path) for key, path in paths.items()}


def update_cost(previous, candidates, out, back):
    """Retain the same destination in all months and its slower direction."""
    if previous is not None:
        candidates, costs = previous
    both = np.maximum(out[candidates], back[candidates])
    keep = both <= LIMIT
    if previous is None:
        return candidates[keep], both[keep]
    return candidates[keep], np.maximum(costs[keep], both[keep])


def yearly_costs(prepared, nodes):
    world, st, climate = (prepared[k] for k in ("world", "statics", "climate"))
    land_nodes = np.flatnonzero(prepared["land"].ravel())
    costs = [None] * len(nodes)
    for month in range(12):
        graph, _ = month_graph(world, st, climate, month, prepared["ports"], prepared["river_places"])
        reverse = graph.T.tocsr()
        for i, node in enumerate(nodes):
            out = dijkstra(graph, indices=int(node), limit=LIMIT)
            back = dijkstra(reverse, indices=int(node), limit=LIMIT)
            costs[i] = update_cost(costs[i], land_nodes, out, back)
        print(f"Link-time sweep · month {month + 1}/12", flush=True)
    return costs


def trip_metrics(costs, nodes, population, cereal):
    """Build nested catchments and order the separately reachable town trips."""
    town_mask = np.zeros(len(population), bool)
    town_mask[nodes] = True
    populations, towns, cereals = (np.zeros((len(BUDGETS), len(nodes))) for _ in range(3))
    nth_days = np.full((len(NTH), len(nodes)), np.inf)
    for i, (cells, days) in enumerate(costs):
        order = np.argsort(days, kind="stable")
        cells, days = cells[order], days[order]
        if cells[0] != nodes[i] or days[0] != 0:
            raise ValueError("A town is the unique zero-time destination from itself")
        positions = np.searchsorted(days, BUDGETS, side="right") - 1
        populations[:, i] = np.cumsum(population[cells])[positions]
        towns[:, i] = np.cumsum(town_mask[cells])[positions] - 1
        cereals[:, i] = np.cumsum(cereal[cells])[positions]
        other_arrivals = days[town_mask[cells] & (cells != nodes[i])]
        for j, n in enumerate(NTH):
            if len(other_arrivals) >= n:
                nth_days[j, i] = other_arrivals[n - 1]
    return dict(people=populations, towns=towns, cereal=cereals, nth_days=nth_days)


def compute(stage, work, mode):
    _, previous, baseline, _, _ = validated_stage(stage)
    work.mkdir(parents=True, exist_ok=True)
    atlas, directory = prepare_mode(stage, work, mode, inventory_atlas_sha256=previous["pre_reach_atlas_sha256"])
    if forest_travel():
        raise ValueError("Use the inherited walking terrain coefficients")
    ready = load(atlas / "inputs.json")
    src = baseline["climates"][mode]
    for key in ("files", "river_network", "settlement_inventory"):
        if ready[key] != src["inputs"][key]:
            raise ValueError(f"{mode} has different {key} from the uniform-pace stage")
    pace_path = verified(stage / f"output/footpath_pace_sensitivity/footpath_pace_{mode}.npz", src["fields_sha256"])
    with np.load(pace_path, allow_pickle=False) as earlier:
        land, nodes, north, pace = (earlier[k] for k in ("land", "nodes", "north", "uniform_pace"))
        old = {name: earlier[name] for name in earlier.files if name.startswith(("uniform_2_", "uniform_4_"))}
    sites = load(directory / f"placed_{mode}_sites.json")["sites"]
    coords = [(v["row"], v["column"]) for v in sites]
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(np.asarray(coords).T, land.shape))
    np.testing.assert_array_equal(pace, np.full(land.shape, src["reference_cost"]["variants"]["uniform"]["min_pace"]))
    placed, density, population, cereal = inventory_arrays(directory / f"placed_{mode}_fields.npz", nodes)
    np.testing.assert_array_equal(placed, land)
    prepared = walking_world(atlas, land, density, coords)
    prepared["statics"] = dict(prepared["statics"], paths=pace)
    outputs = trip_metrics(yearly_costs(prepared, nodes), nodes, population, cereal)
    for days in (2, 4):
        index = int(np.flatnonzero(BUDGETS == days)[0])
        for key in ("people", "towns", "cereal"):
            np.testing.assert_allclose(outputs[key][index], old[f"uniform_{days}_{key}"], rtol=2e-12, atol=1e-6)
    output = atlas / "town_link_time.npz"
    np.savez_compressed(output, land=land, north=north, nodes=nodes, **outputs)
    write_json(atlas / "town_link_time_receipt.json", dict(inputs=ready, fields_sha256=file_hash(output),
               source_uniform_data_sha256=file_hash(pace_path), checkpoint_budgets=[2, 4]))


def summaries(grid, north, cohort, sites, path):
    a, b = np.asarray(cohort["pairs"], int).reshape(-1, 2).T
    if not (north[a].all() and (~north[b]).all()):
        raise ValueError("The fixed comparison pairs disagree with the reporting mask")
    pairs = {**dict(zip(a, b)), **dict(zip(b, a))}
    groups = {REGIONS[0]: np.flatnonzero(north), REGIONS[1]: np.flatnonzero(~north),
              "Matched north": a, "Matched elsewhere": b}
    nth_days, people, towns, cereal = (grid[k] for k in ("nth_days", "people", "towns", "cereal"))
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("town_id", "name", "row", "column", "former_steppe_target", "matched_comparison_id",
                         *(f"days_each_way_to_{n}_other_towns" for n in NTH),
                         *(f"{measure}_at_{days:g}_days_each_way" for days in BUDGETS
                           for measure in ("reachable_people", "other_towns", "marketable_cereal_person_years"))))
        for i, s in enumerate(sites):
            writer.writerow((s["id"], s["name"], s["row"], s["column"], int(north[i]),
                             sites[pairs[i]]["id"] if i in pairs else "",
                             *(v if np.isfinite(v) else "" for v in nth_days[:, i]),
                             *(v for values in zip(people[:, i], towns[:, i].astype(int), cereal[:, i]) for v in values)))
    summary = {}
    for key, group in groups.items():
        reached = {str(n): {f"{t:g}": int(np.count_nonzero(nth_days[i, group] <= t)) for t in (2., 4., LIMIT)}
                   for i, n in enumerate(NTH)}
        curve = {f"{t:g}": dict(median_people=float(np.median(people[i, group])),
                                 p90_people=float(np.quantile(people[i, group], .9)),
                                 median_other_towns=float(np.median(towns[i, group])))
                 for i, t in enumerate(BUDGETS)}
        summary[key] = dict(towns=len(group), curve=curve, threshold_town_counts=reached)
    return summary


def maps(target, land, north, elevation, meta, nodes, arrival):
    rgb, land_up, size = background(land, elevation, meta)
    target_land = np.asarray(Image.fromarray(north).resize(size, Image.Resampling.NEAREST))
    rgb[land_up] = .42 * rgb[land_up] + .58 * np.array([.96, .93, .86])
    rgb[target_land] = .72 * rgb[target_land] + .28 * np.array([.79, .76, .83])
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
    options = []
    for n, duration in zip(NTH, arrival):
        image = base.copy()
        draw = ImageDraw.Draw(image)
        colors = np.where(np.isfinite(duration), np.searchsorted(BANDS, duration, side="right"), len(COLORS) - 1)
        for cx, cy, c in zip(x, y, colors):
            r = 4.5
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=COLORS[c], outline="#faf6ea")
        key = f"neighbors_{n}"
        image.save(target / f"{key}.webp", lossless=True)
        label = "One other town" if n == 1 else f"{n} other towns"
        options.append(dict(value=key, label=label, file=f"{DIRECTORY}/{key}.webp", items=items, note=NOTE,
                            caption=f"Minimum year-round travel days each way to reach {label.lower()}"))
    default = options[1]
    return dict(id=LAYER, label="Time to reach neighboring towns", group="Administration", kind="categories",
                file=default["file"], items=items, note=NOTE, download=f"{DIRECTORY}/town_links.csv",
                variants=dict(label="Neighboring towns", default=default["value"], options=options))


def build(stage, work, output):
    meta, previous, _, matches, source_hashes = validated_stage(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   sources_sha256=source_hashes, producer_sha256=file_hash(Path(__file__)),
                   budgets_days_each_way=BUDGETS.tolist(), max_travel_days_each_way=LIMIT,
                   neighbor_thresholds=list(NTH), climates={})
    with TemporaryDirectory(prefix="town-link-time-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        build_data = bundle / "output/year_round_town_link_time"
        build_data.mkdir()
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            packet = load(work / mode / "town_link_time_receipt.json")
            if packet["inputs"]["stage_atlas_sha256"] != receipt["source_atlas_sha256"]:
                raise ValueError(f"{mode} calculation used a different input atlas")
            raw = verified(work / mode / "town_link_time.npz", packet["fields_sha256"])
            target = folder / DIRECTORY
            target.mkdir()
            elevation = climate_arrays(folder, selected)["elev"]
            sites = load(stage / f"output/generated_river_settlements/placed_{mode}_sites.json")["sites"]
            with np.load(raw, allow_pickle=False) as grid:
                land, north, nodes = (grid[k] for k in ("land", "north", "nodes"))
                np.testing.assert_array_equal(nodes, [s["node"] for s in sites])
                design = matches["climates"][mode]["designs"]["same_roster"]
                packet["summary"] = summaries(grid, north.ravel()[nodes], design, sites, target / "town_links.csv")
                layer = maps(target, land, north, elevation, meta, nodes, grid["nth_days"])
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            packet["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
            receipt["climates"][mode] = packet
            shutil.copyfile(raw, build_data / f"town_link_time_{mode}.npz")
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["year_round_town_link_time"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "year_round_town_link_time_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "year_round_town_link_time_receipt.json")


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
