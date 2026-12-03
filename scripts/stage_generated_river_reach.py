"""Rebuild r71 political reach and directed trade in a paired staging workspace."""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import layer_files, relocate
from add_market_views import render_views
from local_benchmark_protocol import file_hash, write_json
from polity.export import export
from rotclimate.river_network import identity, require_harvest_network

MODES = ("raw", "corrected")
INPUTS = ("atlas.bin", "harvest.bin", "harvest.json", "harvest_provenance.json")
TABLES = {"reach_trade": "market_hinterlands.csv", "reach_defacto": "polities.csv"}


def load(path):
    return json.loads(path.read_text())


def input_receipt(stage):
    data = stage / "atlases/earth_fit/data"
    receipt = load(stage / "stage_receipt.json")
    meta = load(data / "atlas.json")
    if (file_hash(data / "atlas.json") != receipt["combined_atlas_sha256"]
            or identity(meta) != receipt["generated_river_network"]):
        raise ValueError("The combined stage metadata differs from its receipt")
    return data, meta, receipt


def prepare_mode(stage, work, mode):
    source, meta, receipt = input_receipt(stage)
    data = work / mode / "data"
    selected = meta if mode == "raw" else meta["corrected_climate"]
    declared = receipt["climate_inputs"][mode]
    original = source if mode == "raw" else source / "corrected"
    inputs = {name: file_hash(original / name) for name in INPUTS}
    if (inputs["atlas.bin"] != declared["climate_sha256"]
            or inputs["harvest.bin"] != declared["harvest_sha256"]):
        raise ValueError(f"{mode} climate or Harvest differs from the stage receipt")
    inputs["winds12.npz"] = file_hash(source / "winds12.npz")
    scratch_meta = deepcopy(meta)
    scratch_meta.pop("corrected_climate", None)
    for key in ("arrays", "lapse12", "cell_px"):
        scratch_meta[key] = selected[key]
    scratch_meta["harvest"] = dict(selected["harvest"], binary="harvest.bin", metadata="harvest.json")
    scratch_meta["layers"] = []
    require_harvest_network(original, scratch_meta)
    source_identity = dict(mode=mode, files=inputs, stage_atlas_sha256=receipt["combined_atlas_sha256"],
                           river_network=receipt["generated_river_network"], harvest=scratch_meta["harvest"])
    bookmark = data.parent / "inputs.json"
    data.mkdir(parents=True, exist_ok=True)
    if bookmark.exists() and load(bookmark) != source_identity:
        raise ValueError(f"Staging inputs for {mode} changed. Use a fresh work folder.")
    for name in INPUTS:
        shutil.copyfile(original / name, data / name)
    shutil.copyfile(source / "winds12.npz", data / "winds12.npz")
    write_json(data / "atlas.json", scratch_meta)
    write_json(bookmark, source_identity)
    return data.parent


def verify_mode(atlas, output):
    data = atlas / "data"
    meta = load(data / "atlas.json")
    recorded = load(atlas / "inputs.json")
    if any(file_hash(data / name) != checksum for name, checksum in recorded["files"].items()):
        raise ValueError("Political export changed a climate, wind or Harvest input")
    reach = meta["reach"]
    if reach["river_network"] != recorded["river_network"] or reach["trade"]["model"] != "inbound-directed":
        raise ValueError("Expected generated rivers and an inbound-directed build")
    path = output / "polity_map" / f"{atlas.name}.npz"
    with np.load(path, allow_pickle=False) as cache:
        land, claim = cache["land"], cache["claim"]
        owner, mass, density = cache["market_owner"], cache["t_mass"], cache["density"]
        eligible = land & (claim >= 0)
        people = np.where(eligible, density, 0.) * float(cache["cell_km"]) ** 2
        # The routing grid keeps the nearest reachable node outside claimed
        # land too. Only eligible, claimed land contributes market population.
        if np.any((owner < -1) | (owner >= len(mass))):
            raise ValueError("Trade grid contains an invalid market index")
        expected = np.bincount(owner[eligible & (owner >= 0)], weights=people[eligible & (owner >= 0)],
                               minlength=len(mass))
        np.testing.assert_allclose(mass, expected, rtol=2e-12, atol=1e-6)
        unassigned = float(people[owner < 0].sum())
        np.testing.assert_allclose(mass.sum() + unassigned, people.sum(), rtol=2e-12, atol=1e-6)
        flow = cache["e_flow"]
        if not (len(flow) and np.isfinite(flow).all() and (flow > 0).all()):
            raise ValueError("Trade routes must have positive finite weights")
        summary = dict(town_nodes=len(mass), eligible_people=float(people.sum()),
                       assigned_people=float(mass.sum()), unassigned_people=unassigned,
                       routed_entries=len(flow))
    trade = next(layer for layer in meta["layers"] if layer["id"] == "reach_trade")
    if {view["value"] for view in trade["variants"]["options"]} != {"routes", "markets", "market_people"}:
        raise ValueError("The completed export must include all three market views")
    for layer in meta["layers"]:
        for file in layer_files(layer):
            if not (data / file).is_file():
                raise ValueError(f"Missing political layer file {file}")
    return dict(inputs=recorded, reach=reach, summary=summary, cache_sha256=file_hash(path),
                layer_sha256={file: file_hash(data / file) for layer in meta["layers"] for file in layer_files(layer)})


def build_mode(stage, work, mode):
    atlas = prepare_mode(stage, work, mode)
    output = work / "output"
    print(f"Building {mode} political reach and directed trade", flush=True)
    export(atlas, output=output)
    render_views(atlas, output / "polity_map" / f"{mode}.npz")
    seal_mode(atlas, output)


def seal_mode(atlas, output):
    receipt = verify_mode(atlas, output)
    write_json(atlas / "reach_receipt.json", receipt)
    print(json.dumps(receipt["summary"]), flush=True)


def add_farm_layers(farm_site, source, target):
    farm_data = farm_site / "atlases/earth_fit/data"
    data = target / "atlases/earth_fit/data"
    catalog = load(farm_data / "farm_work.json")
    meta = load(source / "atlas.json")
    for mode in MODES:
        packet = catalog["packets"][mode]
        selected = meta if mode == "raw" else meta["corrected_climate"]
        if (packet["expected_harvest_fingerprint"] != selected["harvest"]["fingerprint"]
                or packet["harvest_binary_sha256"] != file_hash(source / selected["harvest"]["binary"])
                or packet["harvest_metadata_sha256"] != file_hash(source / selected["harvest"]["metadata"])):
            raise ValueError(f"{mode} cereal work needs the same Harvest as the stage")
        artifacts = {**packet["image_sha256"], packet["calendar_binary"]: packet["calendar_binary_sha256"],
                     packet["grid"]: packet["grid_sha256"]}
        for name, checksum in artifacts.items():
            path = farm_data / name
            if file_hash(path) != checksum:
                raise ValueError(f"Cereal-work artifact differs from its manifest: {path}")
            shutil.copyfile(path, data / name)
    shutil.copyfile(farm_data / "farm_work.json", data / "farm_work.json")
    atlas = data.parent
    shutil.copyfile(ROOT / "atlas/farm-work.js", atlas / "farm-work.js")
    page = atlas / "index.html"
    html = page.read_text()
    before = '<script src="harvest.js"></script>'
    after = before + '\n<script src="farm-work.js" data-farm-work-enabled></script>'
    if html.count(before) != 1:
        raise ValueError("Unexpected Harvest module in the staging atlas")
    page.write_text(html.replace(before, after, 1))
    shutil.copyfile(ROOT / "reports/CEREAL_WORK_MAPS_20261103.md", target / "reports/CEREAL_WORK_MAPS_20261103.md")
    return dict(manifest_sha256=file_hash(data / "farm_work.json"),
                runtime_sha256=file_hash(atlas / "farm-work.js"),
                summaries={mode: packet["summary"] for mode, packet in catalog["packets"].items()})


def table_hashes(data, cache_path):
    with (data / TABLES["reach_trade"]).open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    with np.load(cache_path, allow_pickle=False) as cache:
        np.testing.assert_array_equal([int(row["market_id"]) for row in rows], np.arange(len(cache["t_mass"])) + 1)
        np.testing.assert_array_equal([(int(row["row"]), int(row["col"])) for row in rows], cache["towns"])
        np.testing.assert_array_equal([float(row["inbound_catchment_people"]) for row in rows], cache["t_mass"])
    return {name: file_hash(data / name) for name in TABLES.values()}


def add_layers(stage, target, work, farm_site=None):
    source, meta, receipt = input_receipt(stage)
    receipts = {}
    for mode in MODES:
        atlas = work / mode
        if not (atlas / "reach_receipt.json").is_file():
            raise ValueError(f"{mode} has no completed political build")
        result = verify_mode(atlas, work / "output")
        if (result != load(atlas / "reach_receipt.json")
                or result["inputs"]["stage_atlas_sha256"] != receipt["combined_atlas_sha256"]
                or result["inputs"]["files"]["winds12.npz"] != file_hash(source / "winds12.npz")):
            raise ValueError(f"{mode} political build differs from its stage inputs or receipt")
        receipts[mode] = result
    shutil.copytree(stage, target)
    atlas = target / "atlases/earth_fit"
    data = atlas / "data"
    for mode, result in receipts.items():
        corrected = mode == "corrected"
        selected = meta["corrected_climate"] if corrected else meta
        folder = data / mode if corrected else data
        origin = work / mode / "data"
        reach_layers = load(origin / "atlas.json")["layers"]
        for layer in reach_layers:
            if layer["id"] in TABLES:
                layer["download"] = TABLES[layer["id"]]
            for file in layer_files(layer):
                shutil.copyfile(origin / file, folder / file)
        political_cache = work / "output/polity_map" / f"{mode}.npz"
        result["tables_sha256"] = table_hashes(folder, political_cache)
        shutil.copytree(origin / "vectors", folder / "vectors", dirs_exist_ok=True)
        selected["layers"] = [layer for layer in selected["layers"] if layer["group"] != "Political reach"]
        selected["layers"] += [relocate(layer) if corrected else layer for layer in reach_layers]
        selected["reach"] = result["reach"]
    catalog = data / "atlas.json"
    write_json(catalog, meta)
    page = atlas / "index.html"
    html = page.read_text()
    before = ("foraging, pasture and language layers. Political and administrative maps are pending a release rebuild.")
    after = ("foraging, pasture and language layers, plus political reach and trade under the base town placement model. "
             "Supply-supported settlement and administrative layers are pending a release rebuild.")
    if html.count(before) != 1:
        raise ValueError("Unexpected heading in the staging atlas")
    page.write_text(html.replace(before, after, 1))
    if farm_site is not None:
        receipt["cereal_work"] = add_farm_layers(farm_site, source, target)
    receipt["pre_reach_atlas_sha256"] = receipt["combined_atlas_sha256"]
    receipt["combined_atlas_sha256"] = file_hash(catalog)
    receipt["political_reach"] = receipts
    write_json(target / "stage_receipt.json", receipt)
    result = dict(
        status="base_political_reach_and_directed_trade_staged",
        atlas_sha256=receipt["combined_atlas_sha256"], river_network=receipt["generated_river_network"],
        sources_sha256={str(path.relative_to(ROOT)): file_hash(path) for path in
                        [Path(__file__), ROOT / "output/herders_20261120/v2_dev.json", *sorted((ROOT / "polity").glob("*.py"))]},
        packets=receipts)
    if farm_site is not None:
        result["cereal_work"] = receipt["cereal_work"]
    write_json(target / "reach_stage_receipt.json", result)


def combine(stage, work, output, farm_site=None):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="reach-stage-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        add_layers(stage, bundle, work, farm_site)
        bundle.rename(output)
    print(output / "reach_stage_receipt.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    request = parser.add_mutually_exclusive_group(required=True)
    request.add_argument("--mode", choices=MODES, help="Build one climate's political outputs")
    request.add_argument("--verify", choices=MODES, help="Verify and record already exported outputs")
    request.add_argument("--out", type=Path, help="Assemble two completed modes into a new staging atlas")
    parser.add_argument("--farm-site", type=Path, help="Include freshly built cereal work maps in the assembled atlas")
    args = parser.parse_args()
    if args.verify:
        seal_mode(args.work.resolve() / args.verify, args.work.resolve() / "output")
    elif args.mode:
        build_mode(args.stage.resolve(), args.work.resolve(), args.mode)
    else:
        combine(args.stage.resolve(), args.work.resolve(), args.out.resolve(),
                args.farm_site.resolve() if args.farm_site else None)


if __name__ == "__main__":
    main()
