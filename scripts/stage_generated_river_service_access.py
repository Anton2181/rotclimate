"""Rebuild recorded administrative links and potential local access for Release 3."""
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
from build_wide_supply_release3 import KCAL
from local_benchmark_protocol import file_hash, write_json
from polity.administrative_hierarchy import LEGS, hierarchy, month_graph, parent_times, reply_times
from polity.coverage_audit import BUDGETS, seasonal_mask, site_codes
from polity.economic_world import prepare
from polity.forest_travel import enabled as forest_travel
from polity.release3_placement import install
from stage_generated_river_governance import background, grain_fields, outline
from stage_generated_river_reach import MODES, input_receipt, load, prepare_mode

INVENTORY = ROOT / "output/administrative_inventory_20261104/review.json"
ACCESS = "administration_local_access"
LINKS = "administration_recorded_replies"
REGIONS = ("All land", "Inside named claims", "Outside named claims")
ACCESS_ITEMS = (("#e6dfce", "No month within travel budget"),
                ("#e0ad5d", "Access in some months"),
                ("#7950a1", "Year-round with unaffiliated towns included"),
                ("#287c6d", "Year-round from affiliated staffed towns"))
REPLY_ITEMS = (("#226d62", "Up to 7 days"), ("#69a879", "7–14 days"),
               ("#dcad66", "14–30 days"), ("#bc6550", "30–60 days"),
               ("#805b87", "Over 60 days"), ("#858689", "Disconnected in at least one month"))


def sources(stage):
    data, meta, receipt = input_receipt(stage)
    staffing = load(stage / "governance_receipt.json")
    grain = load(stage / "grain_supply_receipt.json")
    records = load(INVENTORY)
    if (staffing["atlas_sha256"] != receipt["combined_atlas_sha256"]
            or staffing["source_atlas_sha256"] != grain["atlas_sha256"]
            or staffing["river_network"] != receipt["generated_river_network"]):
        raise ValueError("Use the paired Release 3 governance stage")
    if (records["status"] != "audited_inventory" or (records["width"], records["height"]) != (meta["width"], meta["height"])):
        raise ValueError("The recorded administration inventory does not use this map")
    for path, digest in records["sources_sha256"].items():
        # The historical atlas catalog provided pixel dimensions. The current
        # catalog is validated above against the same recorded dimensions.
        if path != "atlases/earth_fit/data/atlas.json" and file_hash(ROOT / path) != digest:
            raise ValueError(f"Recorded administrative source differs from its audit: {path}")
    for mode in MODES:
        if file_hash(governance_fields(stage, mode)) != staffing["climates"][mode]["artifacts"]["governance_fields.npz"]:
            raise ValueError(f"{mode} has different staffed sites from the audited governance stage")
        if file_hash(grain_fields(stage, mode)) != staffing["climates"][mode]["grain_sha256"]:
            raise ValueError(f"{mode} grain allocations differ from the staffing ledger")
    return data, meta, receipt, staffing, records


def governance_fields(stage, mode):
    return stage / f"output/generated_river_governance/governance_{mode}.npz"


def recorded_nodes(records, registry, land):
    height, width = land.shape
    _, nearest = ndi.distance_transform_edt(~land, return_indices=True)
    locations = {}
    for row in records["commanderies"]:
        if row["status"] == "matched":
            y = int(np.clip(row["y"] * height / records["height"], 0, height - 1))
            x = int(np.clip(row["x"] * width / records["width"], 0, width - 1))
            locations[row["source_id"]] = int(nearest[0, y, x] * width + nearest[1, y, x])
    groups = {parent: [i for i, row in enumerate(registry["links"])
                       if row["status"] == "located" and row["province_id"] == parent]
              for parent in registry["provinces"].values()}
    return locations, groups


def merge_month(graph, land_nodes, providers, reply, locations, groups, registry):
    reverse = graph.T.tocsr()
    coverage = np.zeros((2, len(land_nodes)), np.uint8)
    for group, nodes in enumerate(providers):
        for node in nodes:
            indexes, outward, round_trip = site_codes(graph, reverse, node, land_nodes)
            if np.any(round_trip > outward):
                raise ValueError("Same-site return exceeded outward reach")
            coverage[group, indexes] = np.maximum(coverage[group, indexes], round_trip)
    for parent, links in groups.items():
        if links:
            reply[links] = parent_times(graph, locations[parent], locations[registry["capital_id"]],
                                        [locations[registry["links"][i]["commandery_id"]] for i in links], reverse)
    return coverage


def access_category(affiliated, both, index):
    own = seasonal_mask(affiliated, index)
    combined = seasonal_mask(both, index)
    return np.select((own == 4095, combined == 4095, combined > 0), (3, 2, 1), default=0).astype(np.uint8)


def coverage_summary(words, people, claimed):
    from polity.coverage_audit import aggregate_words
    if not np.isfinite(people).all() or np.any(people < 0):
        raise ValueError("Potential access requires the conserved resident population")
    combined = aggregate_words(words)
    result = {}
    for i, budget in enumerate(BUDGETS):
        classes = access_category(words[0], combined, i)
        areas = {}
        for label, select in zip(REGIONS, (np.ones(len(people), bool), claimed, ~claimed)):
            totals = np.bincount(classes[select], weights=people[select], minlength=len(ACCESS_ITEMS))
            np.testing.assert_allclose(totals.sum(), people[select].sum(), rtol=2e-12, atol=1e-6)
            areas[label] = dict(people=float(totals.sum()), no_month=float(totals[0]), seasonal=float(totals[1]),
                                additional_year_round=float(totals[2]), affiliated_year_round=float(totals[3]))
        result[str(int(budget))] = areas
    return result


def reply_summary(days, registry):
    local, chain = reply_times(days)
    linked = np.array([row["status"] == "located" for row in registry["links"]])
    noncapital = linked & np.array([row["commandery_id"] != registry["capital_id"] for row in registry["links"]])
    result = dict(recorded_seats=len(linked), linked_seats=int(linked.sum()),
                  noncapital_linked=int(noncapital.sum()))
    for name, grid in (("local", local), ("imperial", chain)):
        slow = grid[:, noncapital].max(axis=0)
        median = np.median(slow)
        result[name] = dict(reachable_all_months=int(np.isfinite(slow).sum()),
                            median_worst_days=float(median) if np.isfinite(median) else None,
                            within_30_days_all_months=int((slow <= 30).sum()))
    return result


def compute_mode(stage, work, mode):
    _, _, stage_book, staffing, records = sources(stage)
    atlas, inventory_dir = prepare_mode(stage, work, mode, inventory_atlas_sha256=stage_book["pre_reach_atlas_sha256"])
    if forest_travel():
        raise ValueError("Use the same standard travel costs as the paired governance stage")
    install(inventory_dir)
    r = prepare(atlas)
    roster = load(inventory_dir / f"placed_{mode}_sites.json")["sites"]
    coords = np.array([(s["row"], s["column"]) for s in roster])
    nodes = np.array([s["node"] for s in roster])
    affiliated = np.array([s["actor_index"] >= 0 for s in roster])
    land = r["land"]
    land_nodes = np.flatnonzero(land.ravel())
    np.testing.assert_array_equal(nodes, np.ravel_multi_index(coords.T, land.shape))
    if set(map(tuple, coords)) != {(s["row"], s["col"]) for s in r["towns"]} or len(set(nodes)) != len(nodes):
        raise ValueError("The coverage graph differs from its staged town roster")
    with np.load(inventory_dir / f"placed_{mode}_fields.npz", allow_pickle=False) as inventory:
        np.testing.assert_array_equal(r["world"]["tracks"], inventory["tracks"])
        np.testing.assert_array_equal(land, inventory["land"])
        rural, residents = inventory["rural_central"].ravel(), inventory["residents_central"]
        people = rural.copy()
        people[nodes] += residents
        np.testing.assert_allclose(inventory["people"].sum(), people.sum(), rtol=2e-12, atol=1e-6)
    with np.load(governance_fields(stage, mode), allow_pickle=False) as g:
        np.testing.assert_array_equal(nodes, g["nodes"])
        staffed = g["central_roman_staffed"]
    with np.load(grain_fields(stage, mode), allow_pickle=False) as grain:
        eligible = grain["central_roman_fed"] / KCAL >= staffing["staffing_threshold"]
    np.testing.assert_array_equal(staffed, eligible & affiliated)
    providers = (nodes[staffed], nodes[eligible & ~affiliated])
    if not len(providers[0]) or not len(providers[1]):
        raise ValueError("Both source groups require towns in the staged scenario")
    registry = hierarchy(records)
    locations, groups = recorded_nodes(records, registry, land)
    days = np.full((12, len(registry["links"]), len(LEGS)), np.nan)
    words = np.zeros((2, len(land_nodes)), np.uint32)
    for month in range(12):
        graph, _ = month_graph(r["world"], r["statics"], r["climate"], month, r["ports"], r["river_places"])
        codes = merge_month(graph, land_nodes, providers, days[month], locations, groups, registry)
        words |= codes.astype(np.uint32) << (month * 2)
        print(f"{mode} month {month + 1}/12, {sum(map(len, providers))} service candidates", flush=True)
    grid = atlas / "service_access.npz"
    np.savez_compressed(grid, days=days, words=words, land=land, claim=r["claim"], population=people)
    result = dict(inputs=load(atlas / "inputs.json"), grid_sha256=file_hash(grid),
                  sources=dict(inventory=file_hash(INVENTORY), governance=file_hash(governance_fields(stage, mode))),
                  recorded_hierarchy=registry, located_seat_nodes=locations, replies=reply_summary(days, registry),
                  coverage=coverage_summary(words, people[land_nodes], r["claim"].ravel()[land_nodes] >= 0),
                  affiliated_sites=len(providers[0]), unaffiliated_candidates=len(providers[1]))
    write_json(atlas / "access_receipt.json", result)


def reply_maps(base, days, registry):
    rings = set(registry["provinces"].values())
    maps = {}
    for label, totals in zip(("local", "imperial"), reply_times(days)):
        image = Image.fromarray(np.rint(base * 255).astype(np.uint8))
        draw = ImageDraw.Draw(image)
        for i, seat in enumerate(registry["links"]):
            if seat["status"] != "located":
                continue
            x, y = seat["x"], seat["y"]
            worst = totals[:, i].max()
            rank = np.searchsorted((7, 14, 30, 60), worst, side="left") if np.isfinite(worst) else 5
            if seat["commandery_id"] in rings:
                draw.ellipse((x - 11, y - 11, x + 11, y + 11), outline="#322c25", width=2)
            draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=REPLY_ITEMS[rank][0], outline="#302921", width=1)
        maps[label] = image
    return maps


def write_tables(folder, result, days):
    columns = ("people", "no_month", "seasonal", "additional_year_round", "affiliated_year_round")
    with (folder / "local_access.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("days_each_way", "region", "population", "no_month", "seasonal", "additional_year_round",
                         "affiliated_year_round", "rural_population", "rural_additional_year_round"))
        for budget, regions in result["coverage"].items():
            for label, row in regions.items():
                rural = result["rural_coverage"][budget][label]
                writer.writerow((budget, label, *(row[c] for c in columns), rural["people"], rural["additional_year_round"]))
    with (folder / "recorded_replies.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("commandery_id", "name", "provincial_seat", "status", "model_month", *LEGS,
                         "provincial_reply_days", "imperial_reply_days"))
        local, chain = reply_times(days)
        for month, links in enumerate(days, 1):
            for i, (row, legs) in enumerate(zip(result["recorded_hierarchy"]["links"], links)):
                durations = (*legs, local[month - 1, i], chain[month - 1, i])
                values = ["" if np.isnan(v) else v if np.isfinite(v) else "unreachable" for v in durations]
                writer.writerow((row["commandery_id"], row["name"], row["province_seat"], row["status"], month, *values))


def publish_mode(stage, origin, folder, meta, stage_book, mode):
    from harvest.export import climate_arrays
    from polity.coverage_audit import aggregate_words

    result = load(origin / "access_receipt.json")
    scratch = origin / "data"
    if (result["inputs"]["stage_atlas_sha256"] != stage_book["combined_atlas_sha256"]
            or result["inputs"]["river_network"] != stage_book["generated_river_network"]
            or result["sources"]["governance"] != file_hash(governance_fields(stage, mode))
            or result["sources"]["inventory"] != file_hash(INVENTORY)
            or result["grid_sha256"] != file_hash(origin / "service_access.npz")
            or file_hash(scratch / "atlas.bin") != result["inputs"]["files"]["atlas.bin"]):
        raise ValueError(f"{mode} service access results differ from the matched stage")
    elevation = climate_arrays(scratch, load(scratch / "atlas.json"))["elev"]
    target = folder / "service_access"
    target.mkdir()
    options = []
    with np.load(origin / "service_access.npz", allow_pickle=False) as g:
        land, claim = g["land"], g["claim"]
        base, land_up, size = background(land, elevation, meta)
        words = g["words"]
        combined = aggregate_words(words)
        with np.load(stage / f"output/generated_river_settlements/placed_{mode}_fields.npz", allow_pickle=False) as f:
            result["rural_coverage"] = coverage_summary(words, f["rural_central"][land], claim[land] >= 0)
        shapes = outline(claim, land_up, size)
        yy, xx = np.indices(shapes.shape)
        borders = shapes & ((xx + yy) % 8 < 4)
        palette = np.array([tuple(bytes.fromhex(c[1:])) for c, _ in ACCESS_ITEMS], dtype=np.uint8)
        land_image = np.rint(base * 255).astype(np.uint8)
        items = [dict(color=c, label=label) for c, label in ACCESS_ITEMS] + [
            dict(color="#615850", label="Dashed line · named state claim")]
        for i, budget in enumerate(BUDGETS):
            key = str(int(budget))
            category = np.zeros(land.shape, np.uint8)
            category[land] = access_category(words[0], combined, i)
            image = np.array(Image.fromarray(palette[category]).resize(size, Image.Resampling.NEAREST))
            image[~land_up] = land_image[~land_up]
            image[borders] = [97, 88, 80]
            name = f"access_{key}.webp"
            Image.fromarray(image).save(target / name, lossless=True)
            outside = result["coverage"][key][REGIONS[2]]
            options.append(dict(value=key, label=f"{key} {'day' if budget == 1 else 'days'} each way",
                                file=f"service_access/{name}", items=items,
                                caption=f"{outside['additional_year_round']:,.0f} more residents outside claims within year-round reach",
                                note=("Travel in each model month requires an outward and return leg from the same town, "
                                      "each within the selected time budget. Different towns can provide access in different months. "
                                      "The purple area gains year-round access when unaffiliated towns with enough annual cereal "
                                      "rations for the staffing threshold are also considered. The model measures potential travel "
                                      "to a source, with no allowance for service queues or the kinds of services offered.")))
        reply_options = []
        reply_items = [dict(color=c, label=label) for c, label in REPLY_ITEMS] + [
            dict(color="#322c25", label="Outer ring · recorded provincial capital")]
        for key, image in reply_maps(base, g["days"], result["recorded_hierarchy"]).items():
            name = f"{key}_replies.webp"
            image.save(target / name, lossless=True)
            label = "Provincial reply" if key == "local" else "Capital reply via province"
            count = result["replies"][key]["reachable_all_months"]
            reply_options.append(dict(value=key, label=label, file=f"service_access/{name}", items=reply_items,
                                      caption=f"{count} noncapital seats reachable in every model month",
                                      note=("Dots represent audited commandery seats. Color gives the longest monthly reply time "
                                            "along the recorded hierarchy. Each reply holds the weather fixed through its legs. "
                                            "This is directed travel on the same roads, ports and generated river channels. "
                                            "The table includes unresolved links and distinguishes them from disconnected travel.")))
        write_tables(target, result, g["days"])
    layers = []
    for lid, title, opts, default, table in ((ACCESS, "Potential local service access", options, "2", "local_access.csv"),
                                            (LINKS, "Recorded administrative replies", reply_options, "imperial", "recorded_replies.csv")):
        view = next(v for v in opts if v["value"] == default)
        layer = dict(id=lid, label=title, kind="categories", group="Administration", file=view["file"],
                     items=view["items"], note=view["note"], download=f"service_access/{table}",
                     variants=dict(label="Per-leg travel budget" if lid == ACCESS else "Recorded link",
                                   default=default, options=opts))
        layers.append(relocate(layer) if mode == "corrected" else layer)
    result["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(target.iterdir())}
    return layers, result


def combine(stage, work, output):
    _, meta, previous, _, _ = sources(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="access-stage-", dir=output.parent) as tmp:
        site = Path(tmp) / "bundle"
        shutil.copytree(stage, site)
        atlas = site / "atlases/earth_fit"
        data = atlas / "data"
        receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"],
                       river_network=previous["generated_river_network"],
                       audited_inventory_sha256=file_hash(INVENTORY), budgets_days=list(BUDGETS),
                       producer_sha256=file_hash(Path(__file__)), climates={})
        build = site / "output/generated_river_service_access"
        build.mkdir()
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            layers, result = publish_mode(stage, work / mode, folder, meta, previous, mode)
            selected["layers"].extend(layers)
            receipt["climates"][mode] = result
            shutil.copyfile(work / mode / "service_access.npz", build / f"service_access_{mode}.npz")
        catalog = data / "atlas.json"
        write_json(catalog, meta)
        receipt["atlas_sha256"] = file_hash(catalog)
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["local_service_access"] = {mode: r["atlas_artifacts"] for mode, r in receipt["climates"].items()}
        write_json(site / "stage_receipt.json", previous)
        write_json(site / "service_access_receipt.json", receipt)
        page = atlas / "index.html"
        page.write_text(page.read_text().replace("The administrative hierarchy still needs a rebuild.",
                        "Administration includes recorded reply routes and potential local service access."))
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        report = "GENERATED_RIVER_SERVICE_ACCESS_20261203.md"
        shutil.copyfile(ROOT / "reports" / report, site / "reports" / report)
        site.rename(output)
    print(output / "service_access_receipt.json")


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
