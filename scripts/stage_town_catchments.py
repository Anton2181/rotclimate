"""Measure year-round town catchments with and without roads and minor tracks."""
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
from build_wide_supply_release3 import KCAL, EXTRACTION
from harvest.field_support import field_support
from local_benchmark_protocol import file_hash, write_json
from polity.administrative_hierarchy import month_graph
from polity.control import OFF_PATH
from polity.coverage_audit import BUDGETS, site_codes
from polity.economic_world import prepare
from polity.forest_travel import enabled as forest_travel
from polity.release3_placement import install
from rotclimate.geography import target_fullres
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load, prepare_mode

LAYER = "town_year_round_catchments"
SCENARIOS = {"terrain": "Terrain and waterways", "roads": "Roads and tracks included"}
BANDS = (5_000, 20_000, 50_000, 100_000, 250_000)
COLORS = ("#caad75", "#d4c38c", "#9eb087", "#5a9d8b", "#276a76", "#263857")
REGIONS = ("Former steppe target", "Other land")


def sources(stage):
    data, meta, stage_book = input_receipt(stage)
    access = load(stage / "service_access_receipt.json")
    if (access["atlas_sha256"] != stage_book["combined_atlas_sha256"]
            or access["river_network"] != stage_book["generated_river_network"]):
        raise ValueError("Use the paired Release 3 service access stage")
    return data, meta, stage_book, access


def retain_round_trips(previous, land_nodes, indices, classes):
    """Keep the same town–cell pair in every month and use its worst class."""
    valid = classes > 0
    valid_nodes, valid_classes = land_nodes[indices[valid]], classes[valid]
    if previous is None:
        return valid_nodes, valid_classes
    cells, left, right = np.intersect1d(previous[0], valid_nodes, assume_unique=True, return_indices=True)
    return cells, np.minimum(previous[1][left], valid_classes[right])


def travel_fields(r, scenario, nodes):
    world, st = r["world"], r["statics"]
    land = r["land"]
    land_nodes = np.flatnonzero(land.ravel())
    if scenario == "terrain":
        no_roads = np.zeros(land.shape, bool)
        world = dict(world, road=no_roads, tracks=no_roads, ferry=no_roads)
        st = dict(st, paths=np.full(land.shape, OFF_PATH))
    yearly = [None] * len(nodes)
    for month in range(12):
        graph, _ = month_graph(world, st, r["climate"], month, r["ports"], r["river_places"])
        reverse = graph.T.tocsr()
        for i, node in enumerate(nodes):
            indices, _, round_trip = site_codes(graph, reverse, node, land_nodes)
            yearly[i] = retain_round_trips(yearly[i], land_nodes, indices, round_trip)
        print(f"{scenario} travel · month {month + 1}/12", flush=True)
    return yearly


def north_mask(land):
    lay = Image.fromarray(target_fullres().astype(np.uint8))
    return land & (np.asarray(lay.resize((land.shape[1], land.shape[0]), Image.Resampling.NEAREST)) == 2)


def compute(stage, work, mode):
    _, _, stage_book, access = sources(stage)
    atlas, directory = prepare_mode(stage, work, mode, inventory_atlas_sha256=stage_book["pre_reach_atlas_sha256"])
    if forest_travel():
        raise ValueError("Use the standard travel costs declared for the paired atlas")
    install(directory)
    world = prepare(atlas)
    land = world["land"]
    sites = load(directory / f"placed_{mode}_sites.json")["sites"]
    nodes = np.array([s["node"] for s in sites])
    coords = [(s["row"], s["column"]) for s in sites]
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(np.asarray(coords).T, land.shape))
    if len(set(coords)) != len(coords) or set(coords) != {(s["row"], s["col"]) for s in world["towns"]}:
        raise ValueError("Catchments require the exact matched town roster")
    matched = access["climates"][mode]["inputs"]
    ready = load(atlas / "inputs.json")
    for key in ("files", "river_network", "settlement_inventory"):
        if ready[key] != matched[key]:
            raise ValueError(f"{mode} has different {key} from the matched travel stage")
    northern = north_mask(land)
    with np.load(directory / f"placed_{mode}_fields.npz", allow_pickle=False) as fields:
        np.testing.assert_array_equal(fields["tracks"], world["world"]["tracks"])
        np.testing.assert_array_equal(fields["land"], land)
        population = fields["rural_central"].ravel().copy()
        population[nodes] += fields["residents_central"]
        np.testing.assert_allclose(population.sum(), fields["people"].sum(), rtol=2e-12)
        rural_need = fields["rural_central"].ravel() * KCAL
        cereal = field_support(fields["cereal_potential_kcal"], fields["listed_hours_per_million_kcal"],
                               fields["reaping_hours_per_million_kcal"], rural_need_kcal=rural_need)
    marketable = np.maximum(cereal.produced_kcal - rural_need, 0) * EXTRACTION[0] / KCAL
    is_town = np.zeros(land.size, bool)
    is_town[nodes] = True
    arrays = dict(nodes=nodes, land=land, north=northern)
    summary = {}
    with (atlas / "town_catchments.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("town_id", "row", "column", "name", "former_steppe_target", "travel_scenario",
                         "days_each_way", "year_round_reachable_people", "other_reachable_towns",
                         "reachable_marketable_cereal_person_years"))
        for scenario in SCENARIOS:
            print(f"{mode} · {scenario}", flush=True)
            yearly = travel_fields(world, scenario, nodes)
            for budget in (2, 4):
                reachable, neighbors, grain = np.zeros((3, len(nodes)))
                threshold = 3 - BUDGETS.index(budget)
                for i, (cells, scores) in enumerate(yearly):
                    included = cells[scores >= threshold]
                    if nodes[i] not in included:
                        raise ValueError("Every town must be in its own catchment")
                    reachable[i] = population[included].sum()
                    neighbors[i] = is_town[included].sum() - 1
                    grain[i] = marketable[included].sum()
                key = f"{scenario}_{budget}"
                for field, values in (("people", reachable), ("towns", neighbors), ("cereal", grain)):
                    arrays[f"{key}_{field}"] = values
                north_towns = northern.ravel()[nodes]
                summary[key] = {}
                for region, selected in zip(REGIONS, (north_towns, ~north_towns)):
                    if not selected.any():
                        raise ValueError("Both geographic reporting groups require towns")
                    summary[key][region] = dict(towns=int(selected.sum()), median_people=float(np.median(reachable[selected])),
                                                p90_people=float(np.quantile(reachable[selected], .9)),
                                                median_other_towns=float(np.median(neighbors[selected])),
                                                median_marketable_rations=float(np.median(grain[selected])))
                for i, row in enumerate(sites):
                    writer.writerow((row["id"], row["row"], row["column"], row["name"], int(north_towns[i]),
                                     scenario, budget, reachable[i], int(neighbors[i]), grain[i]))
    result = atlas / "catchments.npz"
    np.savez_compressed(result, **arrays)
    write_json(atlas / "catchment_receipt.json", dict(inputs=ready, artifacts={
        p.name: file_hash(p) for p in (result, atlas / "town_catchments.csv")}, summary=summary))


def publish_mode(stage, work, mode, folder, meta, stage_book):
    from harvest.export import climate_arrays

    scratch = work / mode
    result = load(scratch / "catchment_receipt.json")
    if (result["inputs"]["stage_atlas_sha256"] != stage_book["combined_atlas_sha256"]
            or result["inputs"]["river_network"] != stage_book["generated_river_network"]):
        raise ValueError(f"{mode} results require the matching transport stage")
    for name, checksum in result["artifacts"].items():
        if file_hash(scratch / name) != checksum:
            raise ValueError(f"{mode} catchment artifact differs from its receipt: {name}")
    if file_hash(scratch / "data/atlas.bin") != result["inputs"]["files"]["atlas.bin"]:
        raise ValueError("The terrain packet must match the travel calculation")
    target = folder / "town_catchments"
    target.mkdir()
    shutil.copyfile(scratch / "town_catchments.csv", target / "town_catchments.csv")
    sites = load(stage / f"output/generated_river_settlements/placed_{mode}_sites.json")["sites"]
    elevation = climate_arrays(scratch / "data", load(scratch / "data/atlas.json"))["elev"]
    palette = [f"Under {BANDS[0]:,}", *(f"{lo:,}–{hi:,}" for lo, hi in zip(BANDS, BANDS[1:])),
               f"{BANDS[-1]:,} or more"]
    items = [dict(color=c, label=label) for c, label in zip(COLORS, palette)] + [
        dict(color="#5f514e", label="Dashed outline · former northern steppe target"),
        dict(color="#a3bdcc", label="Generated rivers")]
    options = []
    with np.load(scratch / "catchments.npz", allow_pickle=False) as g:
        land = g["land"]
        np.testing.assert_array_equal(g["nodes"], [s["node"] for s in sites])
        rgb, land_up, size = background(land, elevation, meta)
        edge = ndi.binary_dilation(outline(g["north"], land_up, size)) & land_up
        yy, xx = np.indices(edge.shape)
        rgb[land_up] = .45 * rgb[land_up] + .55 * np.array([.96, .93, .86])
        target_land = np.asarray(Image.fromarray(g["north"]).resize(size, Image.Resampling.NEAREST))
        rgb[target_land] = .45 * rgb[target_land] + .55 * np.array([.83, .78, .82])
        base = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
        draw = ImageDraw.Draw(base)
        for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
            draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
        y, x = np.nonzero(edge & ((xx + yy) % 14 < 7))
        draw.point(list(zip(x, y)), fill="#5f514e")
        for scenario, label in SCENARIOS.items():
            for budget in (2, 4):
                key = f"{scenario}_{budget}"
                image = base.copy()
                draw = ImageDraw.Draw(image)
                counts = g[f"{key}_people"]
                if budget == 4:
                    old = g[f"{scenario}_2_people"]
                    np.testing.assert_array_less(old - 1e-6, counts)
                if scenario == "roads":
                    np.testing.assert_array_less(g[f"terrain_{budget}_people"] - 1e-6, counts)
                colors = np.searchsorted(BANDS, counts, side="right")
                for site, color in zip(sites, colors):
                    x = (site["column"] + .5) * size[0] / land.shape[1]
                    y = (site["row"] + .5) * size[1] / land.shape[0]
                    r = 4.2 if site["marked"] else 3.8
                    draw.ellipse((x - r, y - r, x + r, y + r), fill=COLORS[color],
                                 outline="#262724" if site["marked"] else "#faf6ea")
                name = f"town_catchments/{key}.webp"
                image.save(folder / name, lossless=True)
                north = result["summary"][key][REGIONS[0]]
                options.append(dict(value=key, label=f"{label} · {budget} days each way", file=name, items=items,
                                    caption=f"People within year-round round-trip reach · {north['median_people']:,.0f} median in the former steppe target",
                                    note=("Each dot represents a town. Color counts modeled residents whose origin can reach that town "
                                          "and return within the time budget in all twelve monthly snapshots. Catchments can overlap. "
                                          "The dashed outline is a reporting area and routing crosses it. The terrain scenario keeps "
                                          "ports and generated rivers and uses off-path walking speeds. The other scenario adds roads, "
                                          "tracks, ferries and local footpaths. The CSV also gives other reachable towns and modeled "
                                          "annual marketable cereal before shipping costs.")))
    first = options[0]
    layer = dict(id=LAYER, label="Year-round town catchments", group="Administration", kind="categories",
                 items=first["items"], note=first["note"], file=first["file"], download="town_catchments/town_catchments.csv",
                 variants=dict(label="Transport and per-leg budget", default=first["value"], options=options))
    result["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
    return relocate(layer) if mode == "corrected" else layer, result


def combine(stage, work, output):
    _, meta, previous, _ = sources(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="catchment-stage-", dir=output.parent) as tmp:
        site = Path(tmp) / "bundle"
        shutil.copytree(stage, site)
        atlas = site / "atlases/earth_fit"
        data = atlas / "data"
        receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                       region_source_sha256=file_hash(ROOT / "data/source/climate_target.png"),
                       producer_sha256=file_hash(Path(__file__)), climates={})
        build = site / "output/generated_town_catchments"
        build.mkdir()
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            layer, result = publish_mode(stage, work, mode, folder, meta, previous)
            selected["layers"].append(layer)
            receipt["climates"][mode] = result
            shutil.copyfile(work / mode / "catchments.npz", build / f"catchments_{mode}.npz")
        catalog = data / "atlas.json"
        write_json(catalog, meta)
        receipt["atlas_sha256"] = file_hash(catalog)
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["town_catchments"] = {mode: r["atlas_artifacts"] for mode, r in receipt["climates"].items()}
        write_json(site / "stage_receipt.json", previous)
        write_json(site / "town_catchments_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        report = "NORTHERN_TOWN_CATCHMENTS_20261203.md"
        shutil.copyfile(ROOT / "reports" / report, site / "reports" / report)
        site.rename(output)
    print(output / "town_catchments_receipt.json")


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
        combine(args.stage.resolve(), args.work.resolve(), args.out.resolve())
