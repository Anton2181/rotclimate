"""Pair seasonal cereal continuity with recurring town contact at the same sites."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from earth_center_support import PLAN
from stage_lake_harvest import (
    MODES, ROOT, file_hash, input_receipt, load, north_mask, outline, relocate,
    source_layers, verified, write_json,
)

LAYER = "year_round_center_support"
STORES = (90, 365)
CONTACT = {"annual": "Every month", "seasonal": "Best two months"}
CONTACT_COLUMNS = {"annual": "year_round_at_4_days_each_way", "seasonal": "best_two_months_at_4_days_each_way"}
SCENARIOS = {f"{window}_{store}": (window, store) for store in STORES for window in CONTACT}
DEFAULT = "annual_365"
FOOD_BANDS = (.5, .9)
FOOD_LABELS = ("Under 50%", "50–under 90%", "90% or more")
PEER_BANDS = (1, 3)
PEER_LABELS = ("No peers", "1–2 peers", "3 or more peers")
FOOD_COLORS = ("#936584", "#bc7750", "#1a706e")
RADII = (2.9, 4.7, 6.5)
NOTE = (
    "Town color shows the share of cereal rations served in its leanest modeled month. Dot size shows "
    "how many other towns each allow a separate return trip within four days each way. "
    "Use the menu to change the store capacity and the contact window. In the best two months, the same peers "
    "must be reachable in both consecutive months. All towns are included. "
    "The food allocation uses fixed freight shipments and the harvest timing of the earlier storage scenarios. "
    "The two measures describe support for centers and carry no classification of political organization."
)
SOURCE_FILES = {
    "seasonal_town_cereal": ("seasonal_town_cereal_receipt.json", "seasonal_cereal/towns.csv"),
    "seasonal_town_contact": ("seasonal_town_contact_receipt.json", "seasonal_town_contact/seasonal_town_contact.csv"),
    "settlement_inventory": ("settlement_inventory_receipt.json", "settlement_inventory/towns.csv"),
}


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def lowest_share(row):
    demand = float(row["annual_need_kcal"]) / 12
    deficits = np.array([float(row[f"bin_{i:02d}_unmet_kcal"]) for i in range(1, 13)])
    if not np.isfinite(demand) or demand <= 0 or not np.isfinite(deficits).all():
        raise ValueError(f"Missing ration demand or shortfalls for {row['town_id']}")
    share = 1. - deficits.max() / demand
    if deficits.min() < -1e-8 * demand or share < -1e-8:
        raise ValueError(f"Ration deficits exceed the accounting range for {row['town_id']}")
    return float(np.clip(share, 0., 1.))


def by_key(rows, key):
    indexed = {row[key]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Repeated {key}")
    return indexed


def combine(cereal, contact, inventory):
    sites = by_key(inventory, "id")
    visits = by_key(contact, "town_id")
    food = {store: by_key([r for r in cereal if r["scenario"] == f"harvest_{store}"], "town_id") for store in STORES}
    if visits.keys() != sites.keys() or any(table.keys() != sites.keys() for table in food.values()):
        raise ValueError("The town IDs must agree across the three receipts")
    table = []
    for town_id, site in sites.items():
        travel = visits[town_id]
        rows = [food[s][town_id] for s in STORES]
        if any((row["row"], row["column"]) != (site["row"], site["column"]) for row in (travel, *rows)):
            raise ValueError(f"Town coordinates disagree for {town_id}")
        if any(row["former_steppe_target"] != travel["former_steppe_target"] for row in rows):
            raise ValueError(f"Town reporting area disagrees for {town_id}")
        peers = {window: int(travel[field]) for window, field in CONTACT_COLUMNS.items()}
        if not 0 <= peers["annual"] <= peers["seasonal"]:
            raise ValueError(f"Town contact counts disagree for {town_id}")
        table.append(dict(town_id=town_id, name=site["name"], row=int(site["row"]), column=int(site["column"]),
                          former_steppe_target=int(travel["former_steppe_target"]),
                          matched_comparison_id=travel["matched_comparison_id"],
                          residents=float(site["residents_central"]),
                          lowest_month_share_store_90=lowest_share(rows[0]),
                          lowest_month_share_store_365=lowest_share(rows[1]),
                          year_round_peers=peers["annual"], best_two_month_peers=peers["seasonal"]))
    return table


def series(rows, window, store):
    ration = np.array([r[f"lowest_month_share_store_{store}"] for r in rows])
    key = "year_round_peers" if window == "annual" else "best_two_month_peers"
    peers = np.array([r[key] for r in rows])
    return ration, peers


def summaries(rows):
    index = {r["town_id"]: r for r in rows}
    north = [r for r in rows if r["former_steppe_target"]]
    partners = [index[r["matched_comparison_id"]] for r in north]
    if (len({r["town_id"] for r in partners}) != len(north)
            or any(p["former_steppe_target"] or p["matched_comparison_id"] != n["town_id"]
                   for n, p in zip(north, partners))):
        raise ValueError("Use the existing one-to-one matched north comparison")
    cutoff = float(np.quantile([r["residents"] for r in rows], .9))
    groups = {"Matched north": north, "Matched elsewhere": partners,
              "Largest tenth": [r for r in rows if r["residents"] >= cutoff],
              "Other towns": [r for r in rows if r["residents"] < cutoff]}
    output = {}
    for group, records in groups.items():
        result = dict(towns=len(records), scenarios={})
        for scenario, (window, store) in SCENARIOS.items():
            food, peers = series(records, window, store)
            table = {str(r): {str(p): int(np.sum((food >= r) & (peers >= p))) for p in (1, 3, 5)}
                     for r in (0., .5, .9)}
            result["scenarios"][scenario] = dict(joint_counts=table, median_lowest_month_share=float(np.median(food)),
                                                  median_reachable_peers=float(np.median(peers)))
        output[group] = result
    return dict(largest_tenth_residents=cutoff, groups=output)


def background(meta, fine):
    size = meta["width"], meta["height"]
    land = np.asarray(Image.fromarray(fine["land"]).resize(size, Image.Resampling.NEAREST))
    north = north_mask(fine["land"])
    edge = ndi.binary_dilation(outline(north, land, size)) & land
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    rgb = np.full((*land.shape, 3), (207, 225, 238), dtype=np.uint8)
    rgb[land] = (234, 224, 201)
    image = Image.fromarray(rgb)
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
    draw.point(list(zip(x[dash], y[dash])), fill="#544753")
    return image


def layer_options(target, rows, meta, base):
    height, width = meta["arrays"]["elev"]["shape"]
    x = (np.array([r["column"] for r in rows]) + .5) * base.width / width
    y = (np.array([r["row"] for r in rows]) + .5) * base.height / height
    items = [dict(color=c, label=f"Leanest-month rations · {l}") for c, l in zip(FOOD_COLORS, FOOD_LABELS)] + [
        dict(color="#42484b", label="Small, medium and large dots · 0, 1–2 and 3+ peers"),
        dict(color="#544753", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    options = []
    for key, (window, store) in SCENARIOS.items():
        image = base.copy()
        draw = ImageDraw.Draw(image)
        ration, peers = series(rows, window, store)
        color = np.searchsorted(FOOD_BANDS, ration, side="right")
        radius = np.searchsorted(PEER_BANDS, peers, side="right")
        for i in np.argsort(radius, kind="stable"):
            r = RADII[radius[i]]
            draw.ellipse((x[i] - r, y[i] - r, x[i] + r, y[i] + r), fill=FOOD_COLORS[color[i]], outline="#fffbec")
        image.save(target / f"{key}.webp", lossless=True)
        options.append(dict(value=key, label=f"{store}-day store · {CONTACT[window]}", file=f"{LAYER}/{key}.webp",
                            items=items, note=NOTE, caption="Cereal rations and neighboring towns"))
    default = next(option for option in options if option["value"] == DEFAULT)
    return dict(id=LAYER, label="Food and contact at towns", group="Administration", kind="categories",
                file=default["file"], items=items, note=NOTE, download=f"{LAYER}/town_support.csv",
                variants=dict(label="Cereal storage and travel window", default=DEFAULT, options=options))


def build(stage, output, earth):
    data, meta, previous = input_receipt(stage)
    parent = stage / "satellite_lake_ice_windows_receipt.json"
    old = load(parent)
    earth_check = load(earth)
    river = previous["generated_river_network"]
    if old["atlas_sha256"] != previous["combined_atlas_sha256"] or old["river_network"] != river:
        raise ValueError("Use the paired satellite lake ice duration stage")
    if earth_check["protocol_sha256"] != file_hash(PLAN):
        raise ValueError("Earth check belongs to a different procedure")
    packets = {name: load(stage / file) for name, (file, _) in SOURCE_FILES.items()}
    for name, packet in packets.items():
        if packet["river_network"] != river or any(packet["climates"][m]["atlas_artifacts"] != previous[name][m] for m in MODES):
            raise ValueError(f"{name} source does not match the atlas or river network")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=river,
                   sources_sha256={k: file_hash(stage / f) for k, (f, _) in SOURCE_FILES.items()},
                   earth_check_sha256=file_hash(earth), producer_sha256=file_hash(Path(__file__)),
                   protocol_sha256=file_hash(PLAN), climates={})
    base = background(meta, source_layers())
    with TemporaryDirectory(prefix="center-support-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        for mode in MODES:
            relative = Path() if mode == "raw" else Path("corrected")
            selected = meta if mode == "raw" else meta["corrected_climate"]
            sources = []
            for name, (_, filename) in SOURCE_FILES.items():
                artifacts = packets[name]["climates"][mode]["atlas_artifacts"]
                key = str(relative / filename) if name == "settlement_inventory" else Path(filename).name
                sources.append(read_csv(verified(data / relative / filename, artifacts[key])))
            rows = combine(*sources)
            folder = atlas / "data" / relative / LAYER
            folder.mkdir()
            layer = layer_options(folder, rows, meta, base)
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            with (folder / "town_support.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            receipt["climates"][mode] = dict(towns=len(rows), summary=summaries(rows),
                                             atlas_artifacts={p.name: file_hash(p) for p in sorted(folder.iterdir())})
        write_json(atlas / "data/atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous[LAYER] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / f"{LAYER}_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / f"{LAYER}_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve(), args.earth.resolve())
