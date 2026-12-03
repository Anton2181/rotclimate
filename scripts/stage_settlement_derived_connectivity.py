"""Measure footpaths and settlement-derived tracks before adding the drawn roads."""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from build_wide_supply_release3 import EXTRACTION, KCAL
from harvest.export import climate_arrays
from harvest.field_support import field_support
from local_benchmark_protocol import file_hash, write_json
from polity import control, fields, network, seasons
from polity.coverage_audit import BUDGETS
from polity.forest_travel import enabled as forest_travel
from polity.settle import minor_roads
from polity.transport import ports_of
from rotclimate.geography import target_fullres
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load, prepare_mode
from stage_seasonal_town_cereal import verified
from stage_town_catchments import BANDS, COLORS, REGIONS, travel_fields

LINK_DAYS = 4.
MAP_DAYS = 4
LAYER = "town_settlement_derived_connectivity"
SCENARIOS = {
    "terrain": "Terrain and waterways",
    "paths": "Population-based footpaths",
    "tracks": "Town-to-town tracks added",
    "roads": "Current roads and tracks",
}
METRICS = ("people", "towns", "cereal")
NOTE = (
    "Town dots count residents within a four-day trip in each direction in every month. "
    "The footpath scenario uses local population density. The town-track scenario joins nearby towns on the "
    "reference walking graph, using the same rule for all sites. Both build from terrain and generated waterways. "
    "The current network includes drawn roads, ferries and their associated tracks. The same towns and populations "
    "are used throughout. The outlined former steppe target is a reporting area. The CSV includes two-day and "
    "four-day budgets."
)


def validated_stage(stage):
    _, meta, previous = input_receipt(stage)
    catchment = stage / "town_catchments_receipt.json"
    baseline, matched = load(catchment), load(stage / "matched_town_catchments.json")
    if (previous["combined_atlas_sha256"] != matched["atlas_sha256"]
            or baseline["river_network"] != previous["generated_river_network"]
            or matched["river_network"] != previous["generated_river_network"]
            or file_hash(catchment) != matched["source_catchments_sha256"]):
        raise ValueError("Use the paired matched-town catchment stage")
    return meta, previous, baseline, matched


def walking_world(atlas, land, density, coords):
    """Use the inherited physical transport fields without preparing a road network."""
    data = atlas / "data"
    meta = load(data / "atlas.json")
    arrays = climate_arrays(data, meta)
    shape = land.shape
    cell_km = meta["width"] / shape[1] * meta["mi_per_px"] * 1.609344
    swamp = np.asarray(Image.fromarray((target_fullres() == 5).astype(np.uint8) * 255)
                       .resize((shape[1], shape[0]), Image.Resampling.BOX)) > 127
    empty = np.zeros(shape, bool)
    world = dict(elev=np.asarray(arrays["elev"], float), land=land, biome=arrays["biome"],
                 swamp=swamp, density=density, cell_km=cell_km, tilt=float(meta["world"]["tilt"]),
                 road=empty, ferry=empty, tracks=empty, **fields.generated_river_fields(shape, meta),
                 **fields.map_climate(data, meta, arrays, shape))
    st = network.statics(world)
    nearby = ndi.binary_dilation(st["basin"] > 0, iterations=1)
    return dict(world=world, land=land, statics=st, climate=network.climate(world, st),
                ports=ports_of(coords, st["water"]), river_places=[(y, x) for y, x in coords if nearby[y, x]])


def settlement_tracks(prepared, coords):
    """Apply the existing relative-neighborhood rule to reversible foot travel."""
    world, st = prepared["world"], prepared["statics"]
    land = world["land"]
    foot = control.travel_graph(world["elev"], land, world["road"], st["eta"], world["cell_km"],
                                paths=st["paths"], cross=np.where(st["basin"] > 0, seasons.CROSS_DAYS, 0.))
    # A proposed path must meet the link limit even when each step is charged at
    # the slower directional cost. Boats and ferries provide no shortcuts here.
    both = foot.maximum(foot.T).tocsr()
    tracks, routes, pairs = minor_roads(both, land.shape, world["road"], coords, [], limit_days=LINK_DAYS)
    roster = {tuple(rc): i for i, rc in enumerate(coords)}
    endpoints = {tuple(sorted((roster[path[0]], roster[path[-1]]))) for path in routes}
    if endpoints != pairs or np.any(tracks & ~land):
        raise ValueError("Every proposed pair must have a reversible land route")
    steps = 0.
    for path in routes:
        cells = np.ravel_multi_index(np.asarray(path).T, land.shape)
        price = np.asarray(both[cells[:-1], cells[1:]]).ravel()
        if np.any(price <= 0.) or price.sum() > LINK_DAYS + 1e-10:
            raise ValueError("A track exceeded its reference walking budget")
        steps += np.hypot(*np.diff(path, axis=0).T).sum()
    return tracks, dict(links=len(routes), unique_track_cells=int(tracks.sum()),
                        summed_link_length_km=float(steps * world["cell_km"]))


def inventory_arrays(path, nodes):
    with np.load(path, allow_pickle=False) as fields:
        land, density = fields["land"], fields["density"]
        rural = fields["rural_central"].ravel()
        population = rural.copy()
        population[nodes] += fields["residents_central"]
        np.testing.assert_allclose(population.sum(), fields["people"].sum(), rtol=2e-12)
        need = rural * KCAL
        cereal = field_support(fields["cereal_potential_kcal"], fields["listed_hours_per_million_kcal"],
                               fields["reaping_hours_per_million_kcal"], rural_need_kcal=need)
    grain = np.maximum(cereal.produced_kcal - need, 0) * EXTRACTION[0] / KCAL
    return land, density, population, grain


def new_catchments(world, scenario, nodes, population, cereal):
    tank = np.zeros(world["land"].size, bool)
    tank[nodes] = True
    yearly = travel_fields(world, scenario, nodes)
    metrics = {}
    for days in (2, 4):
        values = np.zeros((len(METRICS), len(nodes)))
        minimum_class = 3 - BUDGETS.index(days)
        for i, (cells, scores) in enumerate(yearly):
            included = cells[scores >= minimum_class]
            if nodes[i] not in included:
                raise ValueError("A catchment must reach its own town")
            values[:, i] = population[included].sum(), tank[included].sum() - 1, cereal[included].sum()
        metrics.update({f"{days}_{k}": a for k, a in zip(METRICS, values)})
    return metrics


def compute(stage, work, mode):
    _, previous, baseline, _ = validated_stage(stage)
    src = baseline["climates"][mode]
    work.mkdir(parents=True, exist_ok=True)
    atlas, directory = prepare_mode(stage, work, mode, inventory_atlas_sha256=previous["pre_reach_atlas_sha256"])
    if forest_travel():
        raise ValueError("Use the same terrain coefficients as the original catchments")
    ready = load(atlas / "inputs.json")
    for key in ("files", "river_network", "settlement_inventory"):
        if ready[key] != src["inputs"][key]:
            raise ValueError(f"{mode} has different {key} from the original catchment stage")
    parent = verified(stage / f"output/generated_town_catchments/catchments_{mode}.npz",
                      src["artifacts"]["catchments.npz"])
    with np.load(parent, allow_pickle=False) as earlier:
        arrays = {key: earlier[key] for key in earlier.files}
    nodes = arrays["nodes"]
    sites = load(directory / f"placed_{mode}_sites.json")["sites"]
    coords = [(s["row"], s["column"]) for s in sites]
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(np.asarray(coords).T, arrays["land"].shape))
    land, density, population, cereal = inventory_arrays(directory / f"placed_{mode}_fields.npz", nodes)
    np.testing.assert_array_equal(land, arrays["land"])
    prepared = walking_world(atlas, land, density, coords)
    print(f"{mode}: routing settlement links", flush=True)
    tracks, geometry = settlement_tracks(prepared, coords)
    print(mode, geometry, flush=True)
    variants = dict(paths=prepared, tracks=dict(prepared, world=dict(prepared["world"], tracks=tracks)))
    for key, world in variants.items():
        print(f"{mode}: {key} on the generated-river graph", flush=True)
        for name, value in new_catchments(world, key, nodes, population, cereal).items():
            arrays[f"{key}_{name}"] = value
    for days in (2, 4):
        for metric in METRICS:
            base, paths, local = (arrays[f"{key}_{days}_{metric}"] for key in ("terrain", "paths", "tracks"))
            if np.any((base > paths + 1e-6) | (paths > local + 1e-6)):
                raise ValueError("Adding a walkable option cannot reduce a town's catchment")
    arrays["settlement_tracks"] = tracks
    path = atlas / "connectivity.npz"
    np.savez_compressed(path, **arrays)
    write_json(atlas / "connectivity_receipt.json", dict(inputs=ready, track_network=geometry,
                                                        catchments_sha256=file_hash(path)))


def statistics(grid, sites, region, design, table, scenarios=SCENARIOS):
    a, b = np.asarray(design["pairs"], int).reshape(-1, 2).T
    if not (region[a].all() and (~region[b]).all()):
        raise ValueError("The fixed matched towns must use the same reporting groups")
    input_mask = (region, ~region)
    groups = {**{k: np.flatnonzero(mask) for k, mask in zip(REGIONS, input_mask)}, "Matched north": a, "Matched elsewhere": b}
    summary = {}
    with table.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("town_id", "name", "row", "column", "former_steppe_target", "matched_comparison_id",
                         "scenario", "days_each_way", "year_round_reachable_people", "other_reachable_towns",
                         "reachable_marketable_cereal_person_years"))
        matching = {**dict(zip(a, b)), **dict(zip(b, a))}
        for key in scenarios:
            for days in (2, 4):
                name = f"{key}_{days}"
                values = [grid[f"{name}_{metric}"] for metric in METRICS]
                summary[name] = {area: dict(towns=len(indices), median_people=float(np.median(values[0][indices])),
                                            p90_people=float(np.quantile(values[0][indices], .9)),
                                            median_other_towns=float(np.median(values[1][indices])),
                                            median_marketable_rations=float(np.median(values[2][indices])))
                                 for area, indices in groups.items()}
                for i, site in enumerate(sites):
                    peer = sites[matching[i]]["id"] if i in matching else ""
                    writer.writerow((site["id"], site["name"], site["row"], site["column"], int(region[i]),
                                     peer, key, days, *(row[i] for row in values)))
    return summary


def catchment_options(target, land, north, elevation, meta, nodes, grid, summary, *,
                      scenarios, note, directory):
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
    x, y = (cols + .5) * size[0] / land.shape[1], (rows + .5) * size[1] / land.shape[0]
    labels = [f"Under {BANDS[0]:,}", *(f"{lo:,}–{hi - 1:,}" for lo, hi in zip(BANDS, BANDS[1:])), f"{BANDS[-1]:,} or more"]
    items = [dict(color=c, label=l) for c, l in zip(COLORS, labels)] + [
        dict(color="#544753", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    options = []
    for key, label in scenarios.items():
        key_stats = summary[f"{key}_{MAP_DAYS}"]
        image = base.copy()
        draw = ImageDraw.Draw(image)
        special_items = list(items)
        if key == "tracks":
            route = Image.fromarray(grid["settlement_tracks"]).resize(size, Image.Resampling.NEAREST)
            image.paste("#bd8c70", (0, 0), route)
            special_items.append(dict(color="#bd8c70", label="Town-to-town tracks"))
        classes = np.searchsorted(BANDS, grid[f"{key}_{MAP_DAYS}_people"], side="right")
        for cx, cy, c in zip(x, y, classes):
            r = 4.4
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=COLORS[c], outline="#faf6ea")
        file = f"{key}.webp"
        image.save(target / file, lossless=True)
        options.append(dict(value=key, label=label, file=f"{directory}/{file}", items=special_items, note=note,
                            caption=f"Matched northern towns: {key_stats['Matched north']['median_people']:,.0f} median reachable residents"))
    return options


def maps(target, land, north, elevation, meta, nodes, grid, summary):
    options = catchment_options(target, land, north, elevation, meta, nodes, grid, summary,
                                scenarios=SCENARIOS, note=NOTE, directory="settlement_connectivity")
    default = options[2]
    return dict(id=LAYER, label="Town catchments by transport network", group="Administration", kind="categories",
                file=default["file"], items=default["items"], note=NOTE, download="settlement_connectivity/towns.csv",
                variants=dict(label="Transport network", default=default["value"], options=options))


def build(stage, work, output):
    meta, previous, _, matched = validated_stage(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   match_receipt_sha256=file_hash(stage / "matched_town_catchments.json"), link_days=LINK_DAYS,
                   producer_sha256=file_hash(Path(__file__)), climates={})
    with TemporaryDirectory(prefix="town-connectivity-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        build_data = bundle / "output/settlement_derived_connectivity"
        build_data.mkdir()
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            packet = load(work / mode / "connectivity_receipt.json")
            if packet["inputs"]["stage_atlas_sha256"] != receipt["source_atlas_sha256"]:
                raise ValueError(f"{mode} calculation used a different input atlas")
            raw = verified(work / mode / "connectivity.npz", packet["catchments_sha256"])
            target = folder / "settlement_connectivity"
            target.mkdir()
            elevation = climate_arrays(folder, selected)["elev"]
            sites = load(stage / f"output/generated_river_settlements/placed_{mode}_sites.json")["sites"]
            with np.load(raw, allow_pickle=False) as grid:
                land, north, nodes = (grid[k] for k in ("land", "north", "nodes"))
                np.testing.assert_array_equal(nodes, [s["node"] for s in sites])
                design = matched["climates"][mode]["designs"]["same_roster"]
                packet["summary"] = statistics(grid, sites, north.ravel()[nodes], design, target / "towns.csv")
                layer = maps(target, land, north, elevation, meta, nodes, grid, packet["summary"])
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            packet["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
            receipt["climates"][mode] = packet
            shutil.copyfile(raw, build_data / f"connectivity_{mode}.npz")
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["settlement_derived_connectivity"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "settlement_derived_connectivity_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "settlement_derived_connectivity_receipt.json")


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
