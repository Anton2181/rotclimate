"""Rebuild Release 3 positions and resident ledgers on the paired r71 stage."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from build_settlement_release2 import build_inventory
from local_benchmark_protocol import file_hash, write_json
from polity.settlement_locations import match_count, prior_tiling_sites
from publish_settlement_release2 import render
import settlement_fantasy_inputs as inputs
from stage_generated_river_reach import MODES, input_receipt, load
from scripts.land_people import FALLOW, FARMED_SHARE

MODE_ID = "settlement_release3_inventory"
SIZE = ROOT / "output/settlement_release2_20261113"
RELEASE = ROOT / "output/settlement_release3_20261113"
PLACEMENT_TEST = ROOT / "output/settlement_placement_iteration_20261113/family_b/results.json"
COLLECTION_RULE = ROOT / "data/settlement_integration_model.json"
MARKED_FIELDS = ("id", "node", "row", "column", "name", "actor", "actor_index",
                 "affiliation_basis", "painted_claim", "marked", "evidence_ids", "join_distance_cells")


def reviewed_inputs():
    size = load(SIZE / "results.json")
    size_review = load(SIZE / "review.json")
    placement = load(PLACEMENT_TEST)
    release = load(RELEASE / "fantasy.json")
    review = load(RELEASE / "placement_review.json")
    if (size_review["status"] != "passed" or size_review["results_sha256"] != file_hash(SIZE / "results.json")
            or not size["sizes"]["primary"]["gate"]["passed"] or not placement["passed"]
            or placement["best_over_all_eight_quadrants"] != "L800"
            or review["status"] != "passed" or review["fantasy_sha256"] != file_hash(RELEASE / "fantasy.json")
            or review["test_sha256"] != file_hash(PLACEMENT_TEST)):
        raise ValueError("Current reviewed placement and size calibration required")
    return size, placement, release


def check_stage_inputs(data, st, stage_receipt, cache_root, mode):
    farm = load(data / "farm_work.json")
    packet = farm["packets"][mode]
    reach = stage_receipt["political_reach"][mode]
    cache_path = cache_root / f"{mode}.npz"
    expected = stage_receipt["cereal_work"]["manifest_sha256"]
    if (file_hash(data / "farm_work.json") != expected
            or file_hash(cache_path) != reach["cache_sha256"]
            or st["meta"]["harvest"]["fingerprint"] != packet["expected_harvest_fingerprint"]
            or file_hash(st["folder"] / "atlas.bin") != reach["inputs"]["files"]["atlas.bin"]
            or file_hash(st["folder"] / "harvest.bin") != packet["harvest_binary_sha256"]
            or file_hash(st["folder"] / "harvest.json") != packet["harvest_metadata_sha256"]
            or file_hash(data / packet["grid"]) != packet["grid_sha256"]
            or file_hash(data / "winds12.npz") != reach["inputs"]["files"]["winds12.npz"]):
        raise ValueError(f"{mode} has mismatching climate, crops, wind or base town inputs")
    return packet, cache_path


def towns(st, mode, release, cache_path):
    archive_path = RELEASE / f"placed_{mode}_sites.json"
    if file_hash(archive_path) != release["climates"][mode]["outputs"][archive_path.name]:
        raise ValueError(f"{mode} marked roster differs from the reviewed source")
    archive = load(archive_path)
    marked = [{key: row[key] for key in MARKED_FIELDS} for row in archive["sites"] if row["marked"]]
    coords = {(row["row"], row["column"]) for row in marked}
    if coords != set(st["marked"]) or len(marked) != len(coords):
        raise ValueError("Marked sites must match the reviewed roster")
    placement = dict(aridity=st["aridity"], marked=st["marked"], dry_water_km=st["dry_water_km"])
    args = st["density"], st["land"], st["water_km"], st["road"], st["elev"], st["cell"]
    with np.load(cache_path, allow_pickle=False) as cache:
        if (not np.array_equal(cache["density"], st["density"])
                or not np.array_equal(cache["land"], st["land"])):
            raise ValueError("The reach scenario and inventory use different terrain or population")
        previous_count = int((cache["kinds"] == "unmarked town").sum())
    base = set(prior_tiling_sites(*args, **placement))
    seat, proposed = match_count(lambda value: prior_tiling_sites(*args, **placement, prior=st["prior"],
                                                                  seat_people=value), len(base))
    if len(proposed) != len(base):
        raise ValueError("The declared count-matched placement could not reproduce the reference count")
    # The Release 3 adapter hands routing builders the order stored in the
    # inventory. Minor roads can use different paths when the start is reversed.
    proposed = sorted(proposed)
    prior_claim = {}
    archived = set()
    for row in archive["sites"]:
        if not row["marked"]:
            archived.add((row["row"], row["column"]))
            name = row["painted_claim"]
            if name:
                record = row["actor"], row["actor_index"], row["affiliation_basis"]
                if prior_claim.setdefault(name, record) != record:
                    raise ValueError(f"Conflicting archived affiliations for {name}")
    sites = list(marked)
    for y, x in proposed:
        name = st["claim_info"].get(int(st["claim_ids"][y, x]), {}).get("name")
        name = name.split(" (")[0] if name else None
        actor, index, basis = prior_claim.get(name, (None, -1, "unresolved"))
        node = int(y * st["shape"][1] + x)
        sites.append(dict(id=f"node_{node}", node=node, row=int(y), column=int(x),
                          name=f"Proposed site {node}", actor=actor, actor_index=index,
                          affiliation_basis=basis, painted_claim=name, marked=False))
    sites.sort(key=lambda town: town["node"])
    if len({s["node"] for s in sites}) != len(sites):
        raise ValueError("Town placements must occupy distinct cells")
    return sites, archive["actors"], proposed, dict(
        marked=len(marked), proposed=len(proposed), archived=len(archived), same_cell_as_archive=len(set(proposed) & archived),
        same_cell_as_base=len(set(proposed) & base), previous_base_proposed=previous_count,
        base_proposed_outside_claims=sum(not st["named_claims"][y, x] for y, x in base),
        proposed_outside_claims=sum(not st["named_claims"][y, x] for y, x in proposed), seat_people=seat)


def make_ledger(st, sites, data, packet):
    rule = load(COLLECTION_RULE)
    nodes = np.array([s["node"] for s in sites])
    owner, access = inputs.collection_paths(st, nodes, rule["collection_base_bin"],
                                            rule["collection_maximum_days_each_way"], seasonal=True)
    local = np.flatnonzero(owner >= 0)
    if (access.shape != (12, len(local)) or not np.array_equal(owner[nodes], np.arange(len(nodes)))
            or np.any(~st["land"].ravel()[local])):
        raise ValueError("Invalid collection cells, seasons or anchor ownership")
    with np.load(data / packet["grid"], allow_pickle=False) as grid:
        if not np.array_equal(grid["land"], st["land_fraction"] > 0):
            raise ValueError("Farm-work and transport land fractions differ")
        cereal = grid["cereal"]
        if not np.isin(cereal, (0, 1, 2)).all():
            raise ValueError("Unexpected cereal choice code")
        chosen_kcal = np.select((cereal == 1, cereal == 2),
                                (st["harvest"]["kcal_wheat"], st["harvest"]["kcal_barley"]), 0.)
        area = st["land_fraction"] * st["cell"] ** 2
        potential = np.where(st["land"], chosen_kcal * 100 * area * st["harvest"]["arable"] * FARMED_SHARE * FALLOW, 0)
        if not np.isfinite(potential).all() or (potential < 0).any():
            raise ValueError("Crop input requires positive finite energy on land")
        work = dict(boundaries=grid["harvest_boundaries"].ravel(),
                    listed_hours=np.nan_to_num(grid["listed_hours_per_million_kcal"]).astype(float).ravel(),
                    reaping_hours=np.nan_to_num(grid["reaping_hours_per_million_kcal"]).astype(float).ravel())
    return dict(people=(st["density"] * st["cell"] ** 2).ravel(), potential_kcal=potential.ravel(),
                local_index=local, owner=owner[local], access=access, nodes=nodes, **work)


def render_layer(atlas_data, out, st, sites, actors, result, mode):
    selected = atlas_data / ("corrected" if mode == "corrected" else "")
    target = selected / "settlement_inventory"
    target.mkdir()
    shutil.copyfile(out / f"placed_{mode}_towns.csv", target / "towns.csv")
    download = "settlement_inventory/towns.csv"
    options = []
    with np.load(out / f"placed_{mode}_fields.npz", allow_pickle=False) as fields:
        f = dict(fields)
    items = [
        dict(color="#59636b", label="Circle area represents modeled town residents"),
        dict(color="#202020", label="Dark outline marks a recorded campaign settlement"),
        dict(color="#ffffff", label="White center marks enough grain in the annual local collection model"),
        dict(color="#a8382b", label="Drawn main roads"),
        dict(color="#8a7458", label="Rebuilt minor tracks"),
        dict(color="#cca985", label="Darker land sends a larger share of residents to towns"),
    ]
    for scenario, label in (("central", "Sliding density · 100–500 people/ha"), ("low", "Flat density · 100 people/ha")):
        file = f"settlement_inventory/towns_{scenario}.webp"
        render(mode, scenario, sites, actors, f, st["meta"], roads=st["road"]).save(selected / file, lossless=True)
        r = result["residents"][scenario]
        note = (f"Generated-river inventory with {len(sites):,} towns and {r['total']:,.0f} modeled town residents. "
                "Placement considers eligible land across the atlas. Proposed sites outside named claims have no assigned polity. "
                "The Release 3 placement rule uses the 800 km heartland prior tested in Han China and Roman regions. "
                "Town sizes use the reviewed Roman built-up area distribution. "
                f"The annual local cereal scenario covers the full needs of {r['local_cereal']['fully_supported_sites']:,} towns. "
                "Trade, political reach and administration still need the new inventory for their downstream rebuild.")
        options.append(dict(value=scenario, label=label, file=file, items=items, note=note,
                            caption=f"{r['share_of_world_people']:.1%} of the modeled population lives in these towns"))
    layer = dict(id=MODE_ID, label="Release 3 town inventory", group="Political reach", kind="categories",
                 controls=[], file=options[0]["file"], items=items, note=options[0]["note"], download=download,
                 variants=dict(label="Density scenario", default="central", options=options))
    if mode == "corrected":
        layer = relocate(layer)
    return layer, {str(file.relative_to(atlas_data)): file_hash(file) for file in sorted(target.iterdir())}


def describe_towns(st, sites, fields):
    rows = np.array([s["row"] for s in sites])
    cols = np.array([s["column"] for s in sites])
    proposed = np.array([not s["marked"] for s in sites])
    named = st["named_claims"][rows, cols]
    with np.load(fields, allow_pickle=False) as data:
        residents = data["residents_central"]
        support = data["local_support_share_central"]
    info = {}
    for label, selection in (("inside_named_claims", proposed & named), ("outside_named_claims", proposed & ~named)):
        y, x = rows[selection], cols[selection]
        info[label] = dict(
            proposed=int(selection.sum()),
            modeled_town_residents=float(residents[selection].sum()),
            towns_meeting_annual_cereal_demand=int(np.sum(selection & (support >= 1))),
            median_density_people_km2=float(np.median(st["density"][y, x])) if len(y) else None,
            median_freshwater_km=float(np.median(st["water_km"][y, x])) if len(y) else None,
            median_rain_to_evaporation=float(np.median(st["aridity"][y, x])) if len(y) else None)
    if any(s["actor_index"] >= 0 for s, outside in zip(sites, proposed & ~named) if outside):
        raise ValueError("An outside proposed site acquired political affiliation")
    return info


def assemble(stage, cache_root, output):
    data, meta, stage_receipt = input_receipt(stage)
    size, placement, release = reviewed_inputs()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="release3-stage-", dir=output.parent) as tmp:
        target = Path(tmp) / "bundle"
        shutil.copytree(stage, target)
        atlas = target / "atlases/earth_fit"
        build = target / "output/generated_river_settlements"
        build.mkdir(parents=True)
        packets = {}
        for mode in MODES:
            print(f"Building Release 3 inventory for {mode}", flush=True)
            st = inputs.world(mode, data)
            packet, cache = check_stage_inputs(data, st, stage_receipt, cache_root, mode)
            sites, actors, proposed, placement_info = towns(st, mode, release, cache)
            ledger = make_ledger(st, sites, data, packet)
            tracks = inputs.tracks(st, proposed)
            sources = dict(atlas_sha256=stage_receipt["combined_atlas_sha256"], base_politics_sha256=file_hash(cache),
                           harvest_fingerprint=st["meta"]["harvest"]["fingerprint"], farm_grid_sha256=packet["grid_sha256"],
                           collection_rule_sha256=file_hash(COLLECTION_RULE))
            extra = dict(tracks=tracks, prior=st["prior"], claimed=st["named_claims"], density=st["density"],
                         marked_cells=np.asarray(st["marked"]), collection_access=ledger["access"],
                         harvest_boundary_bins=ledger["boundaries"], cereal_potential_kcal=ledger["potential_kcal"],
                         listed_hours_per_million_kcal=ledger["listed_hours"], reaping_hours_per_million_kcal=ledger["reaping_hours"])
            result = build_inventory(mode, size, build, sites, st["land"], st["density"], st["cell"], ledger,
                                     ledger["local_index"], ledger["owner"], "placed", extra, sources)
            site_file = build / f"placed_{mode}_sites.json"
            write_json(site_file, dict(sites=sites, actors=actors))
            result["outputs"][site_file.name] = file_hash(site_file)
            layer, files = render_layer(atlas / "data", build, st, sites, actors, result, mode)
            selected = meta if mode == "raw" else meta["corrected_climate"]
            selected["layers"] = [old for old in selected["layers"] if old["id"] != MODE_ID] + [layer]
            result["placement"] = placement_info
            result["proposed_towns_by_claim"] = describe_towns(st, sites, build / f"placed_{mode}_fields.npz")
            result["collection"] = dict(assigned_origin_cells=len(ledger["local_index"]),
                                        all_months_both_directions=int(ledger["access"].all(axis=0).sum()))
            result["atlas_artifacts"] = files
            packets[mode] = result
            print(mode, placement_info, result["collection"], flush=True)
        write_json(atlas / "data/atlas.json", meta)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        page = atlas / "index.html"
        html = page.read_text().replace(
            "Supply-supported settlement and administrative layers are pending a release rebuild.",
            "The staged Release 3 inventory places towns across all eligible land. "
            "Existing reach and trade views use the earlier town inventory. Supply-supported reach and administration are pending.")
        page.write_text(html)
        receipt = dict(status="staged_generated_river_release3_inventory",
                       source_atlas_sha256=stage_receipt["combined_atlas_sha256"],
                       atlas_sha256=file_hash(atlas / "data/atlas.json"),
                       river_network=stage_receipt["generated_river_network"], placement_quadrants=placement["quadrant_wins"],
                       earth_size_review_sha256=file_hash(SIZE / "review.json"),
                       archive_placement_review_sha256=file_hash(RELEASE / "placement_review.json"),
                       producer_sha256=file_hash(Path(__file__)), climates=packets)
        update = deepcopy(stage_receipt)
        update["combined_atlas_sha256"] = receipt["atlas_sha256"]
        update["settlement_inventory"] = {mode: row["atlas_artifacts"] for mode, row in packets.items()}
        write_json(target / "stage_receipt.json", update)
        write_json(target / "settlement_inventory_receipt.json", receipt)
        target.rename(output)
    print(output / "settlement_inventory_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True, help="Paired r71 reach and cereal staging atlas")
    parser.add_argument("--base-cache", type=Path, required=True, help="Directory holding the two base reach NPZs")
    parser.add_argument("--out", type=Path, required=True, help="Fresh folder for the staged site and ledgers")
    args = parser.parse_args()
    assemble(args.stage.resolve(), args.base_cache.resolve(), args.out.resolve())
