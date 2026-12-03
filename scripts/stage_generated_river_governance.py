"""Rebuild food-supported political reach on the paired Release 3 atlas."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from matplotlib.colors import LightSource, to_rgb

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from build_control_v2 import HELD_DAYS, monthly_networks, staffed_reach
from build_control_v21 import apply_pockets
from build_supply_fed_reach_release3 import STAFF, THRESHOLD
from build_wide_supply_release3 import KCAL
from local_benchmark_protocol import file_hash, write_json
from polity.economic_world import prepare
from polity.forest_travel import enabled as forest_travel
from polity.release3_placement import install
from population.export import decode_harvest
from stage_generated_river_reach import MODES, input_receipt, inventory_identity, load, prepare_mode

LAYER = "reach_supply_governance"
STAFF_LAYER = "reach_supply_staffing"
P2_TEST = ROOT / "output/earth_control_20261106/blind2/results_blind2.json"
GEOGRAPHY_TEST = ROOT / "output/geography_control_20261107/blind.json"
STAFF_PLAN = ROOT / "calibration/settlement_downstream_20261113/plan.json"
SCENARIOS = {"central_roman": "Roman marketed share", "central_low_market": "10% marketed",
             "population": "Staffing by town population"}
STAFF_ITEMS = (("#226d62", "Affiliated · reaches staffing threshold"),
               ("#7b5491", "Unaffiliated · reaches the same ration level"),
               ("#ba6a4b", "Below the staffing ration level"))


def sources(stage):
    data, meta, receipt = input_receipt(stage)
    grain = load(stage / "grain_supply_receipt.json")
    reach = load(stage / "reach_stage_receipt.json")
    p2, geography = load(P2_TEST), load(GEOGRAPHY_TEST)
    if (p2["R_star"] != "P2" or p2["decision"]["default"] != "joint365"
            or geography["adopt"] != "F"):
        raise ValueError("The study must use the adopted Earth-tested reach and pocket rules")
    if (grain["atlas_sha256"] != receipt["combined_atlas_sha256"]
            or grain["source_atlas_sha256"] != reach["atlas_sha256"]
            or grain["river_network"] != receipt["generated_river_network"]):
        raise ValueError("Use the paired Release 3 grain stage with matching river and market inputs")
    for mode in MODES:
        packet = grain["climates"][mode]
        if (packet["atlas_artifacts"] != receipt["grain_supply"][mode]
                or packet["inputs"]["settlement_inventory"] != receipt["political_reach"][mode]["inputs"]["settlement_inventory"]
                or packet["artifacts"]["grain_fields.npz"] != file_hash(grain_fields(stage, mode))):
            raise ValueError(f"{mode} has mismatching towns or cereal allocations")
    return data, meta, receipt, grain


def grain_fields(stage, mode):
    return stage / f"output/generated_river_grain/grain_{mode}.npz"


def compute_mode(stage, work, mode):
    _, _, stage_book, supply = sources(stage)
    atlas, inventory_dir = prepare_mode(stage, work, mode, inventory_atlas_sha256=stage_book["pre_reach_atlas_sha256"])
    inventory = load(stage / "settlement_inventory_receipt.json")
    if (inventory_identity(inventory, mode) != supply["climates"][mode]["inputs"]["settlement_inventory"]
            or forest_travel()):
        raise ValueError("The staffing scenario requires the matching Release 3 inventory and standard travel costs")
    install(inventory_dir)
    r = prepare(atlas)
    data = atlas / "data"
    meta = load(data / "atlas.json")
    ai = np.nan_to_num(np.asarray(decode_harvest(data, meta)[1]["aridity"], float))
    roster = load(inventory_dir / f"placed_{mode}_sites.json")
    sites, actors = roster["sites"], roster["actors"]
    coords = np.array([(s["row"], s["column"]) for s in sites])
    nodes = np.array([s["node"] for s in sites])
    aidx = np.array([s["actor_index"] for s in sites])
    land = r["land"]
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(coords.T, land.shape))
    if (len(set(nodes)) != len(nodes) or set(map(tuple, coords)) != {(s["row"], s["col"]) for s in r["towns"]}
            or np.any((aidx < -1) | (aidx >= len(actors)))):
        raise ValueError("Invalid town roster or affiliations for the reach graph")
    with np.load(inventory_dir / f"placed_{mode}_fields.npz", allow_pickle=False) as fields:
        np.testing.assert_array_equal(fields["tracks"], r["world"]["tracks"])
        np.testing.assert_array_equal(fields["density"], r["density"])
        np.testing.assert_array_equal(fields["land"], land)
        people = fields["residents_central"]
    with np.load(grain_fields(stage, mode), allow_pickle=False) as grain:
        np.testing.assert_array_equal(nodes, grain["nodes"])
        support = {k: grain[k + "_fed"] / KCAL for k in SCENARIOS if k != "population"}
    support["population"] = people
    print(f"Building {mode} monthly travel networks for {len(sites):,} towns", flush=True)
    grids, results = dict(nodes=nodes, land=land, claim=r["claim"]), {}
    nets = monthly_networks(r)
    reach_by_staffing = {}
    csv_path = atlas / "staffed_towns.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("scenario", "id", "row", "column", "name", "actor", "marked", "named_claim",
                         "town_residents", "staffing_basis_people", "institutional_staff"))
        for key in SCENARIOS:
            food = support[key]
            if not np.isfinite(food).all() or np.any(food < 0) or np.any(food > people * (1 + 1e-8)):
                raise ValueError("Town support exceeds the matching resident inventory")
            active = (food >= THRESHOLD) & (aidx >= 0)
            network_key = active.tobytes()
            if network_key not in reach_by_staffing:
                held0, who, days, counts = staffed_reach(r, nets, nodes, aidx, active, actors)
                held0 = held0.reshape(land.shape)
                held, owner, territory, pockets, holes = apply_pockets(
                    r, held0, np.where(held0.ravel(), who, -1).reshape(land.shape), ai, len(actors))
                reach_by_staffing[network_key] = held0, days, counts, held, owner, territory, pockets, holes
            held0, days, counts, held, owner, territory, pockets, holes = reach_by_staffing[network_key]
            if (np.any(held & ~land) or np.any((owner >= 0) != held) or np.any(pockets & held)
                    or np.any((territory >= 0) != (held | pockets))):
                raise ValueError("Held land and assigned territories must agree")
            for name, grid in dict(direct=held0, held=held, owner=owner, territory=territory, pockets=pockets,
                                   holes=holes, days=days.reshape(land.shape), staffed=active).items():
                grids[f"{key}_{name}"] = grid
            for i, site in enumerate(sites):
                writer.writerow((key, site["id"], site["row"], site["column"], site["name"], site["actor"] or "",
                                 int(site["marked"]), site["painted_claim"] or "", people[i], food[i],
                                 int(STAFF) if active[i] else 0))
            claimed = r["claim"] >= 0
            results[key] = dict(staffed_sites=int(active.sum()), actors=counts,
                                unaffiliated_at_staffing_threshold=int(((aidx < 0) & (food >= THRESHOLD)).sum()),
                                held_land_share=float(held.sum() / land.sum()),
                                held_km2=float(held.sum() * r["cell_km"]**2),
                                held_outside_claims_km2=float((held & ~claimed).sum() * r["cell_km"]**2),
                                claimed_land_share_held=float((held & claimed).sum() / claimed.sum()),
                                pocket_km2=float(pockets.sum() * r["cell_km"]**2))
            print(mode, key, results[key]["staffed_sites"], results[key]["held_land_share"], flush=True)
    arrays = atlas / "governance_fields.npz"
    np.savez_compressed(arrays, **grids)
    write_json(atlas / "governance_receipt.json",
               dict(inputs=load(atlas / "inputs.json"), grain_sha256=file_hash(grain_fields(stage, mode)),
                    artifacts={p.name: file_hash(p) for p in (arrays, csv_path)}, scenarios=results))


def outline(ids, land, scale):
    """Draw boundaries on land at image resolution."""
    layer = np.asarray(Image.fromarray(ids.astype(np.int16)).resize(scale, Image.Resampling.NEAREST))
    edge = np.zeros_like(land)
    edge[1:] |= (layer[1:] != layer[:-1]) & (land[1:] & land[:-1])
    edge[:, 1:] |= (layer[:, 1:] != layer[:, :-1]) & (land[:, 1:] & land[:, :-1])
    return edge


def background(land, elevation, meta):
    size = meta["width"], meta["height"]
    land_up = np.asarray(Image.fromarray(land).resize(size, Image.Resampling.NEAREST))
    cell_meters = meta["mi_per_px"] * 1609.344 * size[0] / land.shape[1]
    shade = LightSource(azdeg=315, altdeg=45).hillshade(
        np.where(land, elevation, 0), vert_exag=20, dx=cell_meters, dy=cell_meters)
    relief = np.asarray(Image.fromarray(shade.astype(np.float32)).resize(size, Image.Resampling.BILINEAR))
    rgb = np.broadcast_to(np.array([.82, .89, .94]), (*land_up.shape, 3)).copy()
    rgb[land_up] = np.array([.93, .90, .83]) * (.84 + .19 * relief[land_up, None])
    return rgb, land_up, size


def draw_reach(rgb, land, size, grids, key, actors):
    colors = np.array([to_rgb(a["color"]) for a in actors])
    grid = grids[f"{key}_territory"]
    territory = np.asarray(Image.fromarray(grid.astype(np.int16)).resize(size, Image.Resampling.NEAREST))
    assigned = territory >= 0
    rgb[assigned] = .28 * rgb[assigned] + .72 * colors[territory[assigned]]
    pockets = np.asarray(Image.fromarray(grids[f"{key}_pockets"]).resize(size, Image.Resampling.NEAREST))
    y, x = np.indices(pockets.shape)
    rgb[pockets & (((x + y) % 7) < 3)] *= .62
    rgb[outline(grid, land, size)] *= .67
    claim = outline(grids["claim"], land, size) & (((x + y) % 8) < 4)
    rgb[claim] = [.25, .24, .26]
    return Image.fromarray(np.rint(rgb * 255).astype(np.uint8))


def draw_staffing(rgb, land, size, grids, key, sites, rows, meta):
    rgb[land] = .45 * rgb[land] + .55 * np.array([.95, .92, .85])
    image = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a2baca", width=1)
    line = outline(grids["claim"], land, size)
    yy, xx = np.nonzero(line)
    draw.point(list(zip(xx[(xx + yy) % 8 < 4], yy[(xx + yy) % 8 < 4])), fill="#756d63")
    height, width = grids["land"].shape
    for site, row, active in zip(sites, rows, grids[f"{key}_staffed"]):
        x, y = (site["column"] + .5) * size[0] / width, (site["row"] + .5) * size[1] / height
        kind = 0 if active else 1 if float(row["staffing_basis_people"]) >= THRESHOLD else 2
        r = 4.2 if site["marked"] else 3.7
        draw.ellipse((x - r, y - r, x + r, y + r), fill=STAFF_ITEMS[kind][0],
                     outline="#222222" if site["marked"] else "#f8f6f0")
    return image


def layer_for(stage, work, mode, root, meta, stage_book):
    origin = work / mode
    book = load(origin / "governance_receipt.json")
    if (book["inputs"]["stage_atlas_sha256"] != stage_book["combined_atlas_sha256"]
            or book["inputs"]["river_network"] != stage_book["generated_river_network"]
            or book["grain_sha256"] != file_hash(grain_fields(stage, mode))):
        raise ValueError(f"{mode} governance inputs changed")
    for name, checksum in book["artifacts"].items():
        if file_hash(origin / name) != checksum:
            raise ValueError(f"{mode} governance artifact differs from its receipt: {name}")
    model = load(stage / f"output/generated_river_settlements/placed_{mode}_sites.json")
    sites, actors = model["sites"], model["actors"]
    with (origin / "staffed_towns.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    expected = [(key, s["id"], s["row"], s["column"]) for key in SCENARIOS for s in sites]
    if [(s["scenario"], s["id"], int(s["row"]), int(s["column"])) for s in rows] != expected:
        raise ValueError(f"{mode} staffing table must match the stage roster")
    target = root / "supply_governance"
    target.mkdir()
    shutil.copyfile(origin / "staffed_towns.csv", target / "staffed_towns.csv")
    from harvest.export import climate_arrays

    scratch = origin / "data"
    if file_hash(scratch / "atlas.bin") != book["inputs"]["files"]["atlas.bin"]:
        raise ValueError(f"{mode} terrain packet differs from the verified reach inputs")
    elevation = climate_arrays(scratch, load(scratch / "atlas.json"))["elev"]
    reach_items = [dict(color="#626361", label="Dashed line · named state claim"),
                   dict(color="#d5cdba", label="Hatched · territory with limited administration")]
    reach_items.extend(dict(color=a["color"], label=a["name"]) for a in actors)
    staff_items = [dict(color=c, label=label) for c, label in STAFF_ITEMS] + [
        dict(color="#756d63", label="Dashed line · named state claim"),
        dict(color="#a2baca", label="Generated rivers"),
        dict(color="#222222", label="Dark outline · marked settlement")]
    reach_options, staff_options = [], []
    with np.load(origin / "governance_fields.npz", allow_pickle=False) as grids:
        np.testing.assert_array_equal(grids["nodes"], [s["node"] for s in sites])
        base, land, size = background(grids["land"], elevation, meta)
        for key in ("central_roman", "central_low_market"):
            result = book["scenarios"][key]
            reach_name, staff_name = f"reach_{key}.webp", f"staffing_{key}.webp"
            draw_reach(base.copy(), land, size, grids, key, actors).save(target / reach_name, lossless=True)
            scenario_rows = [r for r in rows if r["scenario"] == key]
            draw_staffing(base.copy(), land, size, grids, key, sites, scenario_rows, meta).save(
                target / staff_name, lossless=True)
            reach_options.append(dict(value=key, label=SCENARIOS[key], file=f"{target.name}/{reach_name}",
                                      items=reach_items,
                                      caption=f"{result['held_land_share']:.1%} of land modeled as held",
                                      note=("Named actors can project reach from staffed towns and their nearby road network. "
                                            f"The adopted two-day rule uses all twelve months. There are {result['staffed_sites']:,} "
                                            "affiliated staffed sites in this scenario. The existing geography rule assigns "
                                            "enclosed pockets where appropriate. Dashed lines show painted claims.")))
            staff_options.append(dict(value=key, label=SCENARIOS[key], file=f"{target.name}/{staff_name}", items=staff_items,
                                      caption=f"{result['staffed_sites']:,} sites meet the modeled state staffing rule",
                                      note=(f"The adopted rule requires affiliation and annual cereal rations for {THRESHOLD:g} people, "
                                            f"including {STAFF:g} staff and {THRESHOLD - STAFF:g} civilians. "
                                            f"{result['unaffiliated_at_staffing_threshold']:,} unaffiliated towns meet the same cereal "
                                            "threshold. The CSV lists the two cereal scenarios and a population-based comparison.")))
    layers = []
    for lid, title, opts in ((LAYER, "Food-supported state reach", reach_options),
                             (STAFF_LAYER, "Food-supported town staffing", staff_options)):
        first = opts[0]
        layer = dict(id=lid, label=title, kind="categories", group="Political reach", file=first["file"],
                     items=first["items"], note=first["note"], download=f"{target.name}/staffed_towns.csv",
                     variants=dict(label="Share of cereal surplus marketed", default="central_roman", options=opts))
        layers.append(relocate(layer) if mode == "corrected" else layer)
    book["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
    return layers, book


def combine(stage, work, output):
    _, meta, stage_book, _ = sources(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="governance-stage-", dir=output.parent) as tmp:
        site = Path(tmp) / "bundle"
        shutil.copytree(stage, site)
        atlas = site / "atlases/earth_fit"
        data = atlas / "data"
        receipt = dict(source_atlas_sha256=stage_book["combined_atlas_sha256"],
                       river_network=stage_book["generated_river_network"], staffing_threshold=THRESHOLD,
                       staff_per_site=STAFF, held_days=HELD_DAYS,
                       sources_sha256={str(p.relative_to(ROOT)): file_hash(p) for p in
                                       (Path(__file__), P2_TEST, GEOGRAPHY_TEST, STAFF_PLAN,
                                        ROOT / "scripts/build_control_v2.py", ROOT / "scripts/build_control_v21.py")},
                       climates={})
        build = site / "output/generated_river_governance"
        build.mkdir()
        pending = "Supply-supported reach and administration are pending."
        current = "Food-supported state reach is available. The administrative hierarchy still needs a rebuild."
        for mode in MODES:
            folder = data if mode == "raw" else data / "corrected"
            selected = meta if mode == "raw" else meta["corrected_climate"]
            layers, book = layer_for(stage, work, mode, folder, meta, stage_book)
            for existing in selected["layers"]:
                if existing["id"] == "settlement_release3_inventory":
                    for entry in [existing, *existing["variants"]["options"]]:
                        entry["note"] = entry["note"].replace(pending, current)
            selected["layers"].extend(layers)
            receipt["climates"][mode] = book
            shutil.copyfile(work / mode / "governance_fields.npz", build / f"governance_{mode}.npz")
        catalog = data / "atlas.json"
        write_json(catalog, meta)
        receipt["atlas_sha256"] = file_hash(catalog)
        stage_book["combined_atlas_sha256"] = receipt["atlas_sha256"]
        stage_book["government_supply"] = {mode: book["atlas_artifacts"] for mode, book in receipt["climates"].items()}
        write_json(site / "stage_receipt.json", stage_book)
        write_json(site / "governance_receipt.json", receipt)
        page = atlas / "index.html"
        page.write_text(page.read_text().replace(pending, current))
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        report = "GENERATED_RIVER_GOVERNANCE_20261203.md"
        shutil.copyfile(ROOT / "reports" / report, site / "reports" / report)
        site.rename(output)
    print(output / "governance_receipt.json")
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--mode", choices=MODES)
    action.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode:
        compute_mode(args.stage.resolve(), args.work.resolve(), args.mode)
    else:
        combine(args.stage.resolve(), args.work.resolve(), args.out.resolve())
