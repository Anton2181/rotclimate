"""Rebuild the wider grain scenario on the matched Release 3 atlas."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from build_wide_supply_release3 import DENSITY, EARTH, EXTRACTION, HOURS, KCAL, PLAN, freight_catchments, plan_for
from harvest.field_support import field_support
from local_benchmark_protocol import file_hash, write_json
from polity import wide_supply
from polity.economic_world import prepare
from polity.forest_travel import enabled as forest_travel
from polity.release3_placement import install
from publish_settlement_release2 import radius
from stage_generated_river_reach import MODES, input_receipt, inventory_identity, load, prepare_mode

LAYER = "settlement_grain_supply"
DEFAULT = "central_roman"
DENSITY_LABELS = {"central": "Sliding density", "low": "Flat density"}
STATUS = ("Own freight hinterland", "Fed with town imports", "Cereal shortfall", "No modeled town residents")
COLORS = ("#236753", "#466baf", "#c45133", "#bab7ae")


def scenarios():
    for density in DENSITY:
        for suffix, share, hours in (("roman", EXTRACTION[0], HOURS[0]), ("low_market", EXTRACTION[1], HOURS[0]),
                                     ("low_labor", EXTRACTION[0], HOURS[1])):
            yield f"{density}_{suffix}", density, share, hours


def sources(stage):
    data, meta, receipt = input_receipt(stage)
    reach = load(stage / "reach_stage_receipt.json")
    reviewed = load(EARTH.with_name("review.json"))
    if (reviewed["status"] != "passed" or reviewed["results_sha256"] != file_hash(EARTH)
            or float(load(EARTH)["decision"]["L_used"]) != wide_supply.VALUE_LIMIT_ROAD_KM):
        raise ValueError("The reviewed Roman grain calibration must match the transport limit")
    if (reach["status"] != "release3_political_reach_and_directed_trade_staged"
            or reach["atlas_sha256"] != receipt["combined_atlas_sha256"]
            or reach["river_network"] != receipt["generated_river_network"]
            or reach["settlement_inventory_sha256"] != file_hash(stage / "settlement_inventory_receipt.json")
            or reach["packets"] != receipt["political_reach"]):
        raise ValueError("Use the paired Release 3 market and settlement stage")
    return data, meta, receipt


def ration_plan(grain, need, owner, share, between):
    p = plan_for(grain, need, owner, share, between)
    fed = p["fed"]
    own = np.minimum(p["delivered"], need)
    shipment_total = p["exported"].sum()
    imports = p["received"].sum()
    balance = dict(available=grain.sum(), farm_unshipped=grain.sum() - p["sent"].sum(),
                   farm_transport=p["sent"].sum() - p["delivered"].sum(),
                   local_rations=own.sum(), town_transport=shipment_total - imports,
                   imported_rations=imports, unused_town_surplus=p["excess"].sum() - shipment_total)
    np.testing.assert_allclose(balance["available"], sum(list(balance.values())[1:]), rtol=2e-12, atol=1e-4)
    if (not np.isfinite(fed).all() or np.any(fed < 0) or np.any(fed > need * (1 + 1e-9) + 1e-6)
            or np.any((p["received"] > 0) & (p["exported"] > 0))
            or any(v < -1e-10 * balance["available"] for v in balance.values())):
        raise ValueError("Invalid food ration or freight ledger")
    fed_share = np.divide(fed, need, out=np.zeros_like(fed), where=need > 0)
    status = np.select((need == 0, p["delivered"] >= need * (1 - 1e-9), fed_share >= 1 - 1e-6),
                       (3, 0, 1), default=2)
    return p, fed_share, status, {k: float(v / KCAL) for k, v in balance.items()}


def summarize(need, fed, status, selected):
    counts = np.bincount(status[selected], minlength=len(STATUS))
    demand = float(need[selected].sum())
    return dict(towns={label: int(n) for label, n in zip(STATUS, counts)},
                residents=demand / KCAL, full_ration_equivalents=float(fed[selected].sum() / KCAL),
                share_of_rations=float(fed[selected].sum() / demand) if demand else None)


def compute_mode(stage, work, mode):
    _, _, previous = sources(stage)
    atlas, directory = prepare_mode(stage, work, mode, inventory_atlas_sha256=previous["pre_reach_atlas_sha256"])
    inventory = load(stage / "settlement_inventory_receipt.json")
    if inventory_identity(inventory, mode) != previous["political_reach"][mode]["inputs"]["settlement_inventory"]:
        raise ValueError("The grain and trade rosters differ")
    if forest_travel():
        raise ValueError("The matched reach stage uses the standard terrain travel costs")
    install(directory)
    world = prepare(atlas)
    sites = load(directory / f"placed_{mode}_sites.json")["sites"]
    nodes = np.array([s["node"] for s in sites])
    coords = np.array([(s["row"], s["column"]) for s in sites])
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(coords.T, world["land"].shape))
    if len(set(nodes)) != len(nodes) or set(map(tuple, coords)) != {(s["row"], s["col"]) for s in world["towns"]}:
        raise ValueError("The freight graph must use the exact matched town roster")
    fields_path = directory / f"placed_{mode}_fields.npz"
    with np.load(fields_path, allow_pickle=False) as fields:
        for name in ("land", "density"):
            np.testing.assert_array_equal(fields[name], world[name])
        np.testing.assert_array_equal(fields["tracks"], world["world"]["tracks"])
        np.testing.assert_array_equal(fields["claimed"], world["claim"] >= 0)
        land = fields["land"].ravel()
        potential = fields["cereal_potential_kcal"]
        listed, reaping = fields["listed_hours_per_million_kcal"], fields["reaping_hours_per_million_kcal"]
        towns, rural = ({d: fields[f"{k}_{d}"].ravel() for d in DENSITY} for k in ("residents", "rural"))
    print(f"Routing {mode} cereal freight for {len(sites):,} towns", flush=True)
    owner, share, between = freight_catchments(world, nodes)
    if (not np.isfinite(share).all() or not np.isfinite(between).all() or
            np.any((share < 0) | (share > 1)) or np.any((between < 0) | (between > 1)) or np.any(between.diagonal())):
        raise ValueError("Invalid seasonal delivery shares")
    outside = (world["claim"][tuple(coords.T)] < 0) & np.array([not s["marked"] for s in sites])
    arrays = dict(nodes=nodes, owner=owner.astype(np.int32), share=share, between=between)
    results = {}
    table_path = atlas / "grain_towns.csv"
    with table_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("scenario", "id", "name", "row", "column", "marked", "named_claim", "town_residents",
                         "need_annual_kcal", "hinterland_annual_kcal", "imported_annual_kcal", "exported_annual_kcal",
                         "cereal_share", "supply_status"))
        for key, density, marketed, hours in scenarios():
            rural_need = rural[density] * KCAL
            need = towns[density] * KCAL
            work_budget = field_support(potential, listed, reaping, rural_need_kcal=rural_need, hours_worker_year=hours)
            grain = np.where(land, np.maximum(work_budget.produced_kcal - rural_need, 0.0) * marketed, 0.0)
            plan, fed_share, status, balance = ration_plan(grain, need, owner, share, between)
            for i, site in enumerate(sites):
                writer.writerow((key, site["id"], site["name"], site["row"], site["column"], int(site["marked"]),
                                 site["painted_claim"] or "", towns[density][i], need[i], plan["delivered"][i],
                                 plan["received"][i], plan["exported"][i], fed_share[i], STATUS[status[i]]))
            for name in ("fed", "delivered", "received", "exported"):
                arrays[f"{key}_{name}"] = plan[name]
            arrays[f"{key}_status"] = status
            arrays[f"{key}_shipments"] = np.array([(i, j, v, v * between[i, j]) for (i, j), v in sorted(plan["shipments"].items())]).reshape(-1, 4)
            results[key] = dict(density=density, surplus_market_share=marketed, field_hours=hours,
                                world=summarize(need, plan["fed"], status, np.ones(len(sites), bool)),
                                outside_proposals=summarize(need, plan["fed"], status, outside), grain=balance,
                                shipments=len(plan["shipments"]))
    arrays_path = atlas / "grain_fields.npz"
    np.savez_compressed(arrays_path, **arrays)
    write_json(atlas / "grain_receipt.json", dict(inputs=load(atlas / "inputs.json"), scenarios=results,
               artifacts={p.name: file_hash(p) for p in (table_path, arrays_path)}))
    print(mode, results[DEFAULT]["world"], results[DEFAULT]["outside_proposals"], flush=True)


def map_base(meta, land, reach):
    width, height = meta["width"], meta["height"]
    colors = np.array(((212, 227, 239), (228, 223, 212), (246, 239, 223)), dtype=np.uint8)
    background = colors[np.where(land, 1 + reach, 0)]
    image = Image.fromarray(background).resize((width * 2, height * 2), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((2 * x0, 2 * y0, 2 * x1, 2 * y1), fill="#a3bdcc", width=1)
    return image


def render(base, land_shape, sites, status, residents):
    image = base.copy()
    draw = ImageDraw.Draw(image)
    sx, sy = image.width / land_shape[1], image.height / land_shape[0]
    for i in np.argsort(-residents, kind="stable"):
        site = sites[i]
        x, y = (site["column"] + .5) * sx, (site["row"] + .5) * sy
        r = 2 * radius(residents[i])
        outline = "#202020" if site["marked"] else "#faf8f3"
        draw.ellipse((x - r, y - r, x + r, y + r), fill=COLORS[status[i]], outline=outline)
    return image.resize((image.width // 2, image.height // 2), Image.Resampling.LANCZOS)


def market_label(key, density, marketed, hours):
    assumption = f"{marketed:.1%} marketed" if key.endswith("low_market") else "Roman marketed share"
    return f"{DENSITY_LABELS[density]} · {assumption} · {hours:.0f} field hours"


def layer_for(atlas_source, target, inventory, meta, mode, receipt):
    book = load(atlas_source / "grain_receipt.json")
    if (book["inputs"]["stage_atlas_sha256"] != receipt["combined_atlas_sha256"]
            or book["inputs"]["river_network"] != receipt["generated_river_network"]
            or book["inputs"]["settlement_inventory"] != receipt["political_reach"][mode]["inputs"]["settlement_inventory"]
            or set(book["scenarios"]) != {scenario[0] for scenario in scenarios()}):
        raise ValueError(f"{mode} grain receipt does not match the paired input stage")
    for name, checksum in book["artifacts"].items():
        if file_hash(atlas_source / name) != checksum:
            raise ValueError(f"{mode} grain artifact differs from its receipt: {name}")
    sites = load(inventory / f"placed_{mode}_sites.json")["sites"]
    with (atlas_source / "grain_towns.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    expected = [(key, s["id"], s["row"], s["column"]) for key, *_ in scenarios() for s in sites]
    actual = [(row["scenario"], row["id"], int(row["row"]), int(row["column"])) for row in rows]
    if actual != expected:
        raise ValueError(f"{mode} grain CSV coordinates and scenario rows must match the roster")
    target.mkdir()
    csv_path = target / "grain_towns.csv"
    shutil.copyfile(atlas_source / "grain_towns.csv", csv_path)
    items = [dict(color=c, label=s) for c, s in zip(COLORS, STATUS)] + [
        dict(color="#202020", label="Dark outline · marked settlement"),
        dict(color="#a3bdcc", label="Generated rivers"),
        dict(color="#e4dfd4", label="Land beyond cereal haul range")]
    options = []
    with (np.load(inventory / f"placed_{mode}_fields.npz", allow_pickle=False) as fields,
          np.load(atlas_source / "grain_fields.npz", allow_pickle=False) as grain):
        np.testing.assert_array_equal(grain["nodes"], [s["node"] for s in sites])
        land = fields["land"]
        base = map_base(meta, land, (grain["share"].max(0) > 0).reshape(land.shape))
        for key, density, marketed, hours in scenarios():
            path = target / f"{key}.webp"
            people = fields[f"residents_{density}"]
            result = book["scenarios"][key]
            render(base, land.shape, sites, grain[key + "_status"], people).save(path, lossless=True)
            rate, outside = result["world"]["share_of_rations"], result["outside_proposals"]
            complete = sum(outside["towns"][label] for label in STATUS[:2])
            options.append(dict(value=key, label=market_label(key, density, marketed, hours),
                                file=f"{target.name}/{path.name}", items=items,
                                caption=f"{rate:.1%} of modeled town cereal demand supplied",
                                note=(f"{marketed:.1%} of annual cereal surplus is marketed after rural needs. "
                                      "The freight calculation uses directional road, river and sea costs in four seasons. "
                                      "Town exports come from surplus left after the town feeds itself. Marker size "
                                      "increases with modeled town residents. "
                                      f"{complete:,} of {sum(outside['towns'].values()):,} proposed towns outside named claims "
                                      "meet their full cereal ration. The CSV includes all six scenarios. "
                                      "The calculation covers wheat and barley rations over a year. Judgment about permanent "
                                      "settlement also depends on storage, other foods, and interannual harvest risk.")))
    first = options[0]
    layer = dict(id=LAYER, label="Town cereal supply", kind="categories", group="Political reach",
                 file=first["file"], items=items, note=first["note"], download=f"{target.name}/{csv_path.name}",
                 variants=dict(label="Density, marketed share and field hours", default=DEFAULT, options=options))
    book["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
    return (relocate(layer) if mode == "corrected" else layer), book


def combine(stage, work, output):
    _, meta, previous = sources(stage)
    inventory = stage / "output/generated_river_settlements"
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="grain-stage-", dir=output.parent) as tmp:
        site = Path(tmp) / "site"
        shutil.copytree(stage, site)
        atlas = site / "atlases/earth_fit"
        data = atlas / "data"
        receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"],
                       river_network=previous["generated_river_network"],
                       calibration_sha256=file_hash(EARTH), producer_sha256=file_hash(Path(__file__)),
                       allocation_plan_sha256=file_hash(PLAN), value_limit_road_km=wide_supply.VALUE_LIMIT_ROAD_KM,
                       grain_model_sha256=file_hash(ROOT / "polity/wide_supply.py"),
                       freight_builder_sha256=file_hash(ROOT / "scripts/build_wide_supply_release3.py"),
                       climates={})
        build = site / "output/generated_river_grain"
        build.mkdir()
        for mode in MODES:
            folder = data if mode == "raw" else data / "corrected"
            selected = meta if mode == "raw" else meta["corrected_climate"]
            layer, book = layer_for(work / mode, folder / "grain_supply", inventory, meta, mode, previous)
            selected["layers"].append(layer)
            receipt["climates"][mode] = book
            shutil.copyfile(work / mode / "grain_fields.npz", build / f"grain_{mode}.npz")
        catalog = data / "atlas.json"
        write_json(catalog, meta)
        receipt["atlas_sha256"] = file_hash(catalog)
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["grain_supply"] = {mode: book["atlas_artifacts"] for mode, book in receipt["climates"].items()}
        write_json(site / "stage_receipt.json", previous)
        write_json(site / "grain_supply_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        report = "GENERATED_RIVER_GRAIN_SUPPLY_20261203.md"
        shutil.copyfile(ROOT / "reports" / report, site / "reports" / report)
        site.rename(output)
    print(output / "grain_supply_receipt.json")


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
