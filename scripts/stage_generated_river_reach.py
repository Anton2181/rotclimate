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
from add_market_views import MARKET_CLAIMS, market_claim_classes, render_views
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


def inventory_source(stage, receipt):
    if "settlement_inventory" not in receipt:
        return None, None
    directory = stage / "output/generated_river_settlements"
    manifest = load(stage / "settlement_inventory_receipt.json")
    if (manifest["atlas_sha256"] != receipt["combined_atlas_sha256"]
            or manifest["river_network"] != receipt["generated_river_network"]
            or set(manifest["climates"]) != set(MODES)):
        raise ValueError("The town inventory uses a different staged atlas or river network")
    for mode, packet in manifest["climates"].items():
        if packet["atlas_artifacts"] != receipt["settlement_inventory"][mode]:
            raise ValueError(f"{mode} has conflicting settlement inventory manifests")
        for name, checksum in packet["atlas_artifacts"].items():
            if file_hash(stage / "atlases/earth_fit/data" / name) != checksum:
                raise ValueError(f"{mode} settlement atlas differs from its receipt: {name}")
        for name, checksum in packet["outputs"].items():
            if file_hash(directory / name) != checksum:
                raise ValueError(f"{mode} settlement inventory differs from its receipt: {name}")
    return directory, manifest


def inventory_identity(manifest, mode):
    if manifest is not None:
        return {key: manifest["climates"][mode]["outputs"][f"placed_{mode}_{key}"]
                for key in ("sites.json", "fields.npz")}


def prepare_mode(stage, work, mode, *, inventory_atlas_sha256=None):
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
    inventory_receipt = receipt if inventory_atlas_sha256 is None else dict(
        receipt, combined_atlas_sha256=inventory_atlas_sha256)
    directory, manifest = inventory_source(stage, inventory_receipt)
    if directory is not None:
        source_identity["settlement_inventory"] = inventory_identity(manifest, mode)
    bookmark = data.parent / "inputs.json"
    data.mkdir(parents=True, exist_ok=True)
    if bookmark.exists() and load(bookmark) != source_identity:
        raise ValueError(f"Staging inputs for {mode} changed. Use a fresh work folder.")
    for name in INPUTS:
        shutil.copyfile(original / name, data / name)
    if directory is not None:
        shutil.copyfile(directory / f"placed_{mode}_sites.json", data / "routing_sites.json")
    shutil.copyfile(source / "winds12.npz", data / "winds12.npz")
    write_json(data / "atlas.json", scratch_meta)
    write_json(bookmark, source_identity)
    return data.parent, directory


def verify_mode(atlas, output):
    data = atlas / "data"
    meta = load(data / "atlas.json")
    recorded = load(atlas / "inputs.json")
    if any(file_hash(data / name) != checksum for name, checksum in recorded["files"].items()):
        raise ValueError("Political export changed a climate, wind or Harvest input")
    reach = meta["reach"]
    if reach["river_network"] != recorded["river_network"] or reach["trade"]["model"] != "inbound-directed":
        raise ValueError("Expected generated rivers and an inbound-directed build")
    inventory = recorded.get("settlement_inventory")
    all_land = reach["trade"].get("population_scope") == "all_land"
    if all_land != bool(inventory):
        raise ValueError("The trade population scope has to match the staged town inventory")
    path = output / "polity_map" / f"{atlas.name}.npz"
    with np.load(path, allow_pickle=False) as cache:
        land, claim = cache["land"], cache["claim"]
        owner, mass, density = cache["market_owner"], cache["t_mass"], cache["density"]
        eligible = land if all_land else land & (claim >= 0)
        people = np.where(eligible, density, 0.) * float(cache["cell_km"]) ** 2
        # The routing grid assigns the nearest reachable town. Only the
        # declared population scope contributes market weight.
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
        if inventory:
            routing_sites = data / "routing_sites.json"
            if file_hash(routing_sites) != inventory["sites.json"]:
                raise ValueError("Routing town records differ from the staged inventory")
            roster = load(routing_sites)["sites"]
            by_coord = {(s["row"], s["column"]): s for s in roster}
            positions = [tuple(row) for row in cache["towns"]]
            if (len(by_coord) != len(roster) or set(positions) != by_coord.keys()
                    or len(positions) != len(roster)):
                raise ValueError("Reach and markets must use exactly the staged town coordinates")
            np.testing.assert_array_equal(cache["kinds"] != "unmarked town", [by_coord[p]["marked"] for p in positions])
            market_claim = claim[tuple(cache["towns"].T)]
            outside = market_claim < 0
            unaffiliated = np.array([by_coord[p]["actor_index"] < 0 for p in positions])
            outside_proposed = outside & (cache["kinds"] == "unmarked town")
            if np.any(outside_proposed & ~unaffiliated):
                raise ValueError("A proposed market outside named claims acquired a political affiliation")
            classes = market_claim_classes(claim, market_claim, owner, (people > 0) & (owner >= 0))
            people_by_class = np.bincount(classes[land], weights=people[land], minlength=len(MARKET_CLAIMS))
            np.testing.assert_allclose(people_by_class[-1], unassigned, rtol=2e-12, atol=1e-6)
            summary.update(outside_proposed_markets=int(outside_proposed.sum()),
                           outside_proposed_markets_with_people=int((outside_proposed & (mass > 0)).sum()),
                           people_served_by_outside_proposed_markets=float(mass[outside_proposed].sum()),
                           population_outside_claims=float(people[claim < 0].sum()),
                           market_claim_populations={label: float(p) for (_, label), p in
                                                     zip(MARKET_CLAIMS, people_by_class)})
    trade = next(layer for layer in meta["layers"] if layer["id"] == "reach_trade")
    expected_views = {"routes", "markets", "market_people"}
    if all_land:
        expected_views.add("market_claims")
    if {view["value"] for view in trade["variants"]["options"]} != expected_views:
        raise ValueError("The completed export must include all market views for its population scope")
    for layer in meta["layers"]:
        for file in layer_files(layer):
            if not (data / file).is_file():
                raise ValueError(f"Missing political layer file {file}")
    result = dict(inputs=recorded, reach=reach, summary=summary, cache_sha256=file_hash(path),
                  layer_sha256={file: file_hash(data / file) for layer in meta["layers"] for file in layer_files(layer)})
    if inventory:
        result["vector_sha256"] = {file.name: file_hash(file) for file in sorted((data / "vectors").iterdir())}
    return result


def build_mode(stage, work, mode):
    atlas, directory = prepare_mode(stage, work, mode)
    output = work / "output"
    print(f"Building {mode} political reach and directed trade", flush=True)
    if directory is not None:
        from polity.release3_placement import install
        install(directory)
    export(atlas, output=output, all_land_trade=directory is not None)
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
        if "named_claim" in rows[0]:
            claim = cache["claim"]
            market_claim = claim[tuple(cache["towns"].T)]
            names = cache["names"]
            np.testing.assert_array_equal([row["named_claim"] for row in rows],
                                          [names[i] if i >= 0 else "" for i in market_claim])
            np.testing.assert_array_equal([int(row["marked"]) for row in rows], cache["kinds"] != "unmarked town")
            owner = cache["market_owner"]
            outside = cache["land"] & (claim < 0) & (owner >= 0)
            outside_people = cache["density"][outside] * float(cache["cell_km"]) ** 2
            expected = np.bincount(owner[outside], weights=outside_people, minlength=len(rows))
            np.testing.assert_array_equal([float(row["people_from_outside_named_claims"]) for row in rows], expected)
    return {name: file_hash(data / name) for name in TABLES.values()}


def add_layers(stage, target, work, farm_site=None):
    source, meta, receipt = input_receipt(stage)
    _, inventory = inventory_source(stage, receipt)
    if inventory and farm_site is not None:
        raise ValueError("The settlement stage already includes its verified cereal work inputs")
    receipts = {}
    for mode in MODES:
        atlas = work / mode
        if not (atlas / "reach_receipt.json").is_file():
            raise ValueError(f"{mode} has no completed political build")
        result = verify_mode(atlas, work / "output")
        if (result != load(atlas / "reach_receipt.json")
                or result["inputs"]["stage_atlas_sha256"] != receipt["combined_atlas_sha256"]
                or result["inputs"].get("settlement_inventory") != inventory_identity(inventory, mode)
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
        selected["layers"] = [layer for layer in selected["layers"] if not layer["id"].startswith("reach_")]
        if inventory:
            update_inventory_labels(reach_layers, selected["layers"])
        selected["layers"] += [relocate(layer) if corrected else layer for layer in reach_layers]
        selected["reach"] = result["reach"]
    catalog = data / "atlas.json"
    write_json(catalog, meta)
    page = atlas / "index.html"
    html = page.read_text()
    before = ("foraging, pasture and language layers. Political and administrative maps are pending a release rebuild.")
    after = ("foraging, pasture and language layers, plus political reach and trade under the base town placement model. "
             "Supply-supported settlement and administrative layers are pending a release rebuild.")
    if inventory:
        before = ("The staged Release 3 inventory places towns across all eligible land. "
                  "Existing reach and trade views use the earlier town inventory. Supply-supported reach and administration are pending.")
        after = ("Settlement, transport, political reach and trade use the same staged Release 3 town positions. "
                 "Market hinterlands include inhabited land beyond named claims. Supply-supported reach and administration are pending.")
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
        status="release3_political_reach_and_directed_trade_staged" if inventory
        else "base_political_reach_and_directed_trade_staged",
        atlas_sha256=receipt["combined_atlas_sha256"], river_network=receipt["generated_river_network"],
        sources_sha256={str(path.relative_to(ROOT)): file_hash(path) for path in
                        [Path(__file__), ROOT / "scripts/add_market_views.py", ROOT / "output/herders_20261120/v2_dev.json",
                         *sorted((ROOT / "polity").glob("*.py"))]},
        packets=receipts)
    if inventory:
        result["settlement_inventory_sha256"] = file_hash(stage / "settlement_inventory_receipt.json")
        report = "GENERATED_RIVER_MARKETS_AND_CLAIMS_20261203.md"
        shutil.copyfile(ROOT / "reports" / report, target / "reports" / report)
    if farm_site is not None:
        result["cereal_work"] = receipt["cereal_work"]
    write_json(target / "reach_stage_receipt.json", result)


def update_inventory_labels(reach_layers, other_layers):
    layers = {layer["id"]: layer for layer in reach_layers}
    for key, label in (("reach_control", "Access to roads and towns"),
                       ("reach_control_winter", "Access in the hardest month"),
                       ("reach_months", "Months within a day of roads and towns")):
        layer = layers[key]
        layer["label"] = label
        layer["unit"] = layer["unit"].replace("control", "access")
        layer["note"] = (
            "This travel measure includes unaffiliated towns. Use De facto and de jure for the model of named state holdings. "
            "The access score uses exp(−effective travel days), with adjustments for the rank of the destination "
            "and local relief. The annual view averages access across the twelve months. "
            "The hardest-month option uses each cell’s least accessible month. "
            "A day of travel corresponds to about 37% access."
        )
    layers["reach_towns"]["note"] = (
        "The verified Release 3 town inventory supplies the proposed positions. The 800 km heartland "
        "placement rule was tested in Han China and Roman regions. The generated freshwater network and "
        "modeled countryside density inform placement across eligible land. Minor roads join neighbouring "
        "places by the cheapest modeled walking routes. Ports lie within two cells of the water."
    )
    for layer in other_layers:
        if layer["id"] == "settlement_release3_inventory":
            stale = "Trade, political reach and administration still need the new inventory for their downstream rebuild."
            current = "Trade and base political reach use these town positions. Supply-supported reach and administration are pending."
            layer["note"] = layer["note"].replace(stale, current)
            for view in layer["variants"]["options"]:
                view["note"] = view["note"].replace(stale, current)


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
