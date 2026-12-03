"""Compare footpath contrasts at equal average land walking cost."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from harvest.export import climate_arrays
from local_benchmark_protocol import file_hash, write_json
from polity import control
from polity.forest_travel import enabled as forest_travel
from stage_generated_river_reach import MODES, input_receipt, load, prepare_mode
from stage_seasonal_town_cereal import verified
from stage_settlement_derived_connectivity import (
    BANDS, COLORS, MAP_DAYS, catchment_options, inventory_arrays, new_catchments, statistics, walking_world,
)

LAYER = "town_footpath_pace_sensitivity"
DIRECTORY = "footpath_pace"
CONTRASTS = {"uniform": 0., "half": .5}
SCENARIOS = {
    "terrain": "Off-path reference",
    "uniform": "Uniform path pace",
    "half": "Half density contrast",
    "paths": "Full density contrast",
}
NOTE = (
    "Town dots count residents reachable within four days each way in every month. The uniform, half and full "
    "scenarios have the same atlas-wide mean reference walking cost over land edges. They differ in how strongly "
    "path pace varies with population density. Slope, weather and generated waterways still affect travel. The "
    "off-path reference uses the inherited slower pace. The town roster and modeled populations are the same "
    "throughout. The CSV includes all four scenarios at two and four days each way."
)


def mean_cost_paces(world, st):
    """Match the dry-land edge walking cost before fords and monthly weather."""
    original = st["paths"]
    row, col, undivided = control.foot_edges(world["elev"], world["land"], world["road"], st["eta"],
                                            world["cell_km"], paths=np.ones_like(original))
    if not len(undivided):
        raise ValueError("There must be land walking edges to match the reference cost")

    def total_time(pace):
        flat = pace.ravel()
        return np.sum(undivided / (.5 * (flat[row] + flat[col])))

    fixed_cost = total_time(original)
    uniform = float(undivided.sum() / fixed_cost)
    summary = dict(directed_land_edges=len(row), full_contrast_mean_days_per_edge=float(fixed_cost / len(row)),
                   variants={})
    fields = {}
    land = world["land"]
    for key, fraction in CONTRASTS.items():
        mixed = (1 - fraction) * uniform + fraction * original
        matched = mixed * (total_time(mixed) / fixed_cost)
        cost = total_time(matched)
        np.testing.assert_allclose(cost, fixed_cost, rtol=2e-13)
        if np.any((matched[land] < control.OFF_PATH - 1e-12) | (matched[land] > 1 + 1e-12)):
            raise ValueError("The matched pace must remain within the inherited on-path and off-path bounds")
        fields[key] = matched
        summary["variants"][key] = dict(contrast_fraction=fraction, mean_days_per_edge=float(cost / len(row)),
                                        min_pace=float(matched[land].min()), max_pace=float(matched[land].max()))
    return fields, summary


def stage_inputs(stage):
    _, meta, previous = input_receipt(stage)
    manifest = stage / "settlement_derived_connectivity_receipt.json"
    baseline, matches = load(manifest), load(stage / "matched_town_catchments.json")
    if (previous["combined_atlas_sha256"] != baseline["atlas_sha256"]
            or baseline["river_network"] != previous["generated_river_network"]
            or baseline["source_atlas_sha256"] != matches["atlas_sha256"]
            or file_hash(stage / "matched_town_catchments.json") != baseline["match_receipt_sha256"]):
        raise ValueError("Use the paired settlement-derived connectivity stage")
    return meta, previous, baseline, matches, manifest


def compute(stage, work, mode):
    _, previous, baseline, _, _ = stage_inputs(stage)
    work.mkdir(parents=True, exist_ok=True)
    atlas, directory = prepare_mode(stage, work, mode, inventory_atlas_sha256=previous["pre_reach_atlas_sha256"])
    if forest_travel():
        raise ValueError("Use the original walking terrain coefficients")
    ready = load(atlas / "inputs.json")
    ref = baseline["climates"][mode]
    for key in ("files", "river_network", "settlement_inventory"):
        if ready[key] != ref["inputs"][key]:
            raise ValueError(f"{mode} has different {key} from the matched transport stage")
    source = verified(stage / f"output/settlement_derived_connectivity/connectivity_{mode}.npz",
                      ref["catchments_sha256"])
    with np.load(source, allow_pickle=False) as parent:
        arrays = {key: parent[key] for key in parent.files
                  if key in ("nodes", "land", "north") or key.startswith(("terrain_", "paths_"))}
    nodes = arrays["nodes"]
    sites = load(directory / f"placed_{mode}_sites.json")["sites"]
    coords = [(v["row"], v["column"]) for v in sites]
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(np.asarray(coords).T, arrays["land"].shape))
    land, density, population, cereal = inventory_arrays(directory / f"placed_{mode}_fields.npz", nodes)
    np.testing.assert_array_equal(land, arrays["land"])
    prepared = walking_world(atlas, land, density, coords)
    paces, costs = mean_cost_paces(prepared["world"], prepared["statics"])
    print(f"{mode} dry walking comparison", costs, flush=True)
    for key, pace in paces.items():
        scenario = dict(prepared, statics=dict(prepared["statics"], paths=pace))
        for name, value in new_catchments(scenario, key, nodes, population, cereal).items():
            arrays[f"{key}_{name}"] = value
        for days in (2, 4):
            for metric in ("people", "towns", "cereal"):
                if np.any(arrays[f"{key}_{days}_{metric}"] + 1e-6 < arrays[f"terrain_{days}_{metric}"]):
                    raise ValueError("A pace above the off-path reference cannot reduce catchments")
        arrays[f"{key}_pace"] = pace
    path = atlas / "footpath_pace.npz"
    np.savez_compressed(path, **arrays)
    write_json(atlas / "footpath_pace_receipt.json",
               dict(inputs=ready, reference_cost=costs, fields_sha256=file_hash(path)))


def build(stage, work, output):
    meta, previous, _, matches, manifest = stage_inputs(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   source_connectivity_sha256=file_hash(manifest), producer_sha256=file_hash(Path(__file__)), climates={})
    with TemporaryDirectory(prefix="footpath-pace-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        build_data = bundle / "output/footpath_pace_sensitivity"
        build_data.mkdir()
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            packet = load(work / mode / "footpath_pace_receipt.json")
            if packet["inputs"]["stage_atlas_sha256"] != receipt["source_atlas_sha256"]:
                raise ValueError(f"{mode} calculation used a different input atlas")
            raw = verified(work / mode / "footpath_pace.npz", packet["fields_sha256"])
            target = folder / DIRECTORY
            target.mkdir()
            elevation = climate_arrays(folder, selected)["elev"]
            sites = load(stage / f"output/generated_river_settlements/placed_{mode}_sites.json")["sites"]
            with np.load(raw, allow_pickle=False) as grid:
                land, north, nodes = (grid[k] for k in ("land", "north", "nodes"))
                np.testing.assert_array_equal(nodes, [s["node"] for s in sites])
                design = matches["climates"][mode]["designs"]["same_roster"]
                packet["summary"] = statistics(grid, sites, north.ravel()[nodes], design, target / "towns.csv", SCENARIOS)
                options = catchment_options(target, land, north, elevation, meta, nodes, grid, packet["summary"],
                                           scenarios=SCENARIOS, note=NOTE, directory=DIRECTORY)
            default = options[1]
            layer = dict(id=LAYER, label="Footpath pace and town catchments", group="Administration", kind="categories",
                         file=default["file"], items=default["items"], note=NOTE, download=f"{DIRECTORY}/towns.csv",
                         variants=dict(label="Walking pace along paths", default=default["value"], options=options))
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            packet["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
            receipt["climates"][mode] = packet
            shutil.copyfile(raw, build_data / f"footpath_pace_{mode}.npz")
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["footpath_pace_sensitivity"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "footpath_pace_sensitivity_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "footpath_pace_sensitivity_receipt.json")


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
