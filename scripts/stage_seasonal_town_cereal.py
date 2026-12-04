"""Hold annual freight fixed and measure the cereal stores needed between arrivals."""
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
from build_wide_supply_release3 import EARTH, KCAL
from harvest.export import climate_arrays
from harvest.field_support import field_support
from harvest.food_stocks import minimum_zero_loss_capacity, periodic_food_year
from local_benchmark_protocol import file_hash, write_json
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load
from stage_town_catchments import REGIONS

LAYER = "town_seasonal_cereal"
ANNUAL = "central_roman"
MONTHS, YEAR_DAYS = 12, 365
STORE_DAYS = (90, 365)
LOSS_PER_YEAR, IMPORT_DELAY = 0.05, 1
MODELS = {
    "even_90": ("Even deliveries", 90),
    "even_365": ("Even deliveries", 365),
    "harvest_90": ("Harvest-timed deliveries", 90),
    "harvest_365": ("Harvest-timed deliveries", 365),
}
COLORS = ("#20756c", "#e7bb55", "#e68940", "#c2554e", "#6a3258")
BANDS = (1, 3, 6, 9)
LABELS = ("0 months", "1–2 months", "3–5 months", "6–8 months", "9–12 months")
NOTE = (
    "Town dots count months when cereal arrivals and stored grain fall short of the modeled allotment. "
    "Even deliveries divide the annual food basket evenly. Harvest-timed deliveries use the first optimal "
    "harvest month in each source cell and delay intertown imports by one month. Both retain identical "
    "annual freight, calculated with generated rivers. Stores lose 5% per year if continuously held. "
    "The outlined former steppe target is used only for reporting. This comparison repeats one climate "
    "year and covers cereal rather than all food. It does not model monthly freight capacity or political control."
)


def verified(path, checksum):
    if file_hash(path) != checksum:
        raise ValueError(f"{path} differs from its source receipt")
    return path


def local_arrivals(owner, share, grain, months, towns):
    """Put each cell's season-weighted annual deliveries in its harvest month."""
    arrivals = np.zeros(MONTHS * towns)
    for indices, shares in zip(owner, share):
        used = (indices >= 0) & (shares > 0) & (grain > 0)
        arrivals += np.bincount(months[used] * towns + indices[used],
                                weights=grain[used] * shares[used] / len(owner), minlength=arrivals.size)
    return arrivals.reshape(MONTHS, towns)


def town_arrivals(local, delivered, shipments):
    """Split local receipts between town stores and the recorded outbound cargoes."""
    source, target = shipments[:, :2].astype(int).T
    shipped, received = shipments[:, 2:].T
    exported = np.bincount(source, weights=shipped, minlength=len(delivered))
    imports = np.bincount(target, weights=received, minlength=len(delivered))
    if np.any(exported > delivered + 1e-8 * np.maximum(1, delivered)):
        raise ValueError("A town cannot export more cereal than it receives from farms")
    shares = np.divide(local, delivered, out=np.zeros_like(local), where=delivered > 0)
    retained = shares * np.maximum(delivered - exported, 0)
    inbound = np.zeros_like(retained)
    for month, share in enumerate(shares):
        inbound[(month + IMPORT_DELAY) % MONTHS] = np.bincount(
            target, weights=share[source] * received, minlength=len(delivered))
    total = retained + inbound
    np.testing.assert_allclose(total.sum(0), delivered - exported + imports, rtol=2e-12, atol=1e-5)
    return total, exported, imports


def annual_sources(stage, atlas_data, mode, grain_book, catchment_book):
    grain = grain_book["climates"][mode]
    catchments = catchment_book["climates"][mode]
    inventory = grain["inputs"]["settlement_inventory"]
    if any(grain["inputs"][key] != catchments["inputs"][key]
           for key in ("settlement_inventory", "files", "river_network")):
        raise ValueError("Annual freight and catchments must have matching towns, climate and generated rivers")
    inputs = {
        "catchments": verified(stage / f"output/generated_town_catchments/catchments_{mode}.npz",
                               catchments["artifacts"]["catchments.npz"]),
        "grain": verified(stage / f"output/generated_river_grain/grain_{mode}.npz", grain["artifacts"]["grain_fields.npz"]),
        "climate": verified(atlas_data / "atlas.bin", grain["inputs"]["files"]["atlas.bin"]),
    }
    for kind, sha in inventory.items():
        inputs[kind] = verified(stage / f"output/generated_river_settlements/placed_{mode}_{kind}", sha)
    return inputs, grain["scenarios"][ANNUAL]


def grain_schedule(inputs, annual):
    sites = load(inputs["sites.json"])["sites"]
    with (np.load(inputs["fields.npz"], allow_pickle=False) as fields,
          np.load(inputs["catchments"], allow_pickle=False) as catchments,
          np.load(inputs["grain"], allow_pickle=False) as grain):
        nodes, land, north = (catchments[k] for k in ("nodes", "land", "north"))
        np.testing.assert_array_equal(nodes, [s["node"] for s in sites])
        np.testing.assert_array_equal(nodes, grain["nodes"])
        np.testing.assert_array_equal(land, fields["land"])
        need = fields["residents_central"].ravel() * KCAL
        rural_need = fields["rural_central"].ravel() * KCAL
        support = field_support(fields["cereal_potential_kcal"], fields["listed_hours_per_million_kcal"],
                                fields["reaping_hours_per_million_kcal"], rural_need_kcal=rural_need,
                                hours_worker_year=annual["field_hours"])
        marketed = np.where(land.ravel(), np.maximum(support.produced_kcal - rural_need, 0)
                            * annual["surplus_market_share"], 0)
        bits = fields["harvest_boundary_bins"].ravel()
        if np.any((marketed > 0) & (bits == 0)) or np.any(bits >> MONTHS):
            raise ValueError("Marketed crops must have a valid harvest month")
        calendar = ((bits[None, :] >> np.arange(MONTHS)[:, None]) & 1) > 0
        first, last = calendar.argmax(0), MONTHS - 1 - calendar[::-1].argmax(0)
        delivered, sent, got, fed, shipments = (
            grain[f"{ANNUAL}_{name}"] for name in ("delivered", "exported", "received", "fed", "shipments"))
        schedules = []
        owner, share = grain["owner"], grain["share"]
        for months in (first, last):
            local = local_arrivals(owner, share, marketed, months, len(sites))
            np.testing.assert_allclose(local.sum(0), delivered, rtol=2e-12, atol=1e-5)
            arrivals, exported, imports = town_arrivals(local, delivered, shipments)
            np.testing.assert_allclose(exported, sent, rtol=2e-12, atol=1e-5)
            np.testing.assert_allclose(imports, got, rtol=2e-12, atol=1e-5)
            schedules.append(arrivals)
        net = delivered - sent + got
        np.testing.assert_allclose(np.minimum(net, need), fed, rtol=2e-12, atol=1e-5)
    even = np.broadcast_to(np.maximum(net, 0) / MONTHS, schedules[0].shape)
    return sites, land, north, nodes, need, fed, even, *schedules


def run_year(arrivals, need, days):
    monthly_need = np.broadcast_to(need / MONTHS, arrivals.shape)
    result = periodic_food_year(arrivals, monthly_need, need * days / YEAR_DAYS,
                                loss_fraction_year=LOSS_PER_YEAR, step_days=YEAR_DAYS / MONTHS, record=True)
    missing = result.unmet_path > monthly_need * 1e-7
    return dict(short_months=missing.sum(0), unmet_kcal=result.unmet_path,
                consumed_kcal=result.consumed, spoiled_kcal=result.spoiled, overflow_kcal=result.overflow)


def summarize(need, funded, region, minimum_days, results, alternate):
    summary = {}
    for mask, label in ((region, REGIONS[0]), (~region, REGIONS[1])):
        selected = mask & (need > 0)
        annual_full = selected & funded
        summary[label] = dict(
            towns=int(mask.sum()), modeled_ration_towns=int(selected.sum()), annually_funded=int(annual_full.sum()),
            median_lossless_store_days=float(np.median(minimum_days[annual_full])) if annual_full.any() else None,
            p90_lossless_store_days=float(np.quantile(minimum_days[annual_full], .9)) if annual_full.any() else None,
            variants={key: dict(
                towns_with_shortfall=int(np.sum(selected & (v["short_months"] > 0))),
                annually_funded_with_shortfall=int(np.sum(annual_full & (v["short_months"] > 0))),
                median_short_months=float(np.median(v["short_months"][selected])) if selected.any() else None,
                share_rations_served=float(v["consumed_kcal"][selected].sum() / need[selected].sum()) if selected.any() else None)
                for key, v in results.items()},
            alternative_last_harvest={f"store_{days}": int(np.sum(annual_full & (v["short_months"] > 0)))
                                      for days, v in alternate.items()},
        )
    return summary


def maps(target, land, north, elevation, meta, sites, need, results):
    rgb, land_up, size = background(land, elevation, meta)
    rgb[land_up] = .42 * rgb[land_up] + .58 * np.array([.96, .93, .86])
    north_up = np.asarray(Image.fromarray(north).resize(size, Image.Resampling.NEAREST))
    rgb[north_up] = .72 * rgb[north_up] + .28 * np.array([.79, .76, .83])
    edge = ndi.binary_dilation(outline(north, land_up, size)) & land_up
    base = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
    draw = ImageDraw.Draw(base)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    draw.point(list(zip(x[dash], y[dash])), fill="#544753")
    for key, result in results.items():
        image = base.copy()
        draw = ImageDraw.Draw(image)
        colors = np.searchsorted(BANDS, result["short_months"], side="right")
        for site, color, demand in zip(sites, colors, need):
            x = (site["column"] + .5) * size[0] / land.shape[1]
            y = (site["row"] + .5) * size[1] / land.shape[0]
            r = 4.8 if site["marked"] else 4.3
            draw.ellipse((x - r, y - r, x + r, y + r),
                         fill=COLORS[color] if demand else "#b1aaa2",
                         outline="#292724" if site["marked"] else "#faf6ea")
        image.save(target / f"{key}.webp", lossless=True)


def publish(mode, target_dir, inputs, annual, meta, selected):
    target = target_dir / "seasonal_cereal"
    target.mkdir()
    sites, land, north, nodes, need, annual_fed, even, harvest, last = grain_schedule(inputs, annual)
    region = north.ravel()[nodes]
    monthly_need = np.broadcast_to(need / MONTHS, harvest.shape)
    ideal = minimum_zero_loss_capacity(harvest, monthly_need)
    funded = (need > 0) & np.isfinite(ideal)
    minimum_days = np.divide(ideal * YEAR_DAYS, need, out=np.zeros_like(need), where=need > 0)
    results = {key: run_year(harvest if key.startswith("harvest_") else even, need, days)
               for key, (_, days) in MODELS.items()}
    np.testing.assert_allclose(results["even_90"]["consumed_kcal"], annual_fed, rtol=2e-12, atol=1e-5)
    np.testing.assert_allclose(results["even_365"]["consumed_kcal"], annual_fed, rtol=2e-12, atol=1e-5)
    tolerance = 1e-8 * np.maximum(1, need)
    small, large = (results[f"harvest_{days}"]["consumed_kcal"] for days in STORE_DAYS)
    if np.any((large + tolerance < small) | (large > annual_fed + tolerance)):
        raise ValueError("Seasonal ration coverage must rise with storage and stay within the annual allocation")
    alternate = {days: run_year(last, need, days) for days in STORE_DAYS}
    summary = summarize(need, funded, region, minimum_days, results, alternate)
    with (target / "towns.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("town_id", "name", "row", "column", "former_steppe_target", "scenario", "annual_need_kcal",
                         "annual_freight_rations_kcal", "annual_arrivals_kcal", "annual_consumed_kcal",
                         "spoiled_kcal", "overflow_kcal", "short_months", "lossless_harvest_store_days",
                         *(f"bin_{month + 1:02d}_unmet_kcal" for month in range(MONTHS))))
        for key, v in results.items():
            arrival = harvest if key.startswith("harvest_") else even
            for i, site in enumerate(sites):
                writer.writerow((site["id"], site["name"], site["row"], site["column"], int(region[i]), key, need[i],
                                 annual_fed[i], arrival[:, i].sum(), v["consumed_kcal"][i], v["spoiled_kcal"][i],
                                 v["overflow_kcal"][i], v["short_months"][i], minimum_days[i] if funded[i] else "",
                                 *v["unmet_kcal"][:, i]))
    elevation = climate_arrays(target_dir, selected)["elev"]
    maps(target, land, north, elevation, meta, sites, need, results)
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#b1aaa2", label="No modeled cereal allotment"),
        dict(color="#544753", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    options = [
        dict(value=key, label=f"{name} · {days}-day store", file=f"seasonal_cereal/{key}.webp", items=items, note=NOTE,
             caption="Months with a cereal shortfall") for key, (name, days) in MODELS.items()
    ]
    default = options[-1]
    layer = dict(id=LAYER, label="Seasonal town cereal", group="Food and work", kind="categories",
                 file=default["file"], items=items, note=NOTE, download="seasonal_cereal/towns.csv",
                 variants=dict(label="Delivery timing and store size", default=default["value"], options=options))
    return (relocate(layer) if mode == "corrected" else layer,
            dict(inputs={k: file_hash(p) for k, p in inputs.items()}, summary=summary,
                 atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())}))


def build(stage, output):
    _, meta, previous = input_receipt(stage)
    grain_manifest = stage / "grain_supply_receipt.json"
    catchment_manifest = stage / "town_catchments_receipt.json"
    grain_book, catchment_book = load(grain_manifest), load(catchment_manifest)
    network = previous["generated_river_network"]
    if (previous["combined_atlas_sha256"] != catchment_book["atlas_sha256"]
            or network != grain_book["river_network"] or network != catchment_book["river_network"]
            or file_hash(EARTH) != grain_book["calibration_sha256"]):
        raise ValueError("The matched catchment stage and reviewed cereal freight are required")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="seasonal-cereal-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=network,
                       source_grain_sha256=file_hash(grain_manifest), source_catchments_sha256=file_hash(catchment_manifest),
                       annual_scenario=ANNUAL, store_days=list(STORE_DAYS), monthly_bins=MONTHS,
                       storage_loss_fraction_per_year=LOSS_PER_YEAR, intertown_delivery_delay_bins=IMPORT_DELAY,
                       food_stocks_sha256=file_hash(ROOT / "harvest/food_stocks.py"),
                       field_support_sha256=file_hash(ROOT / "harvest/field_support.py"),
                       producer_sha256=file_hash(Path(__file__)), climates={})
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            inputs, annual = annual_sources(stage, folder, mode, grain_book, catchment_book)
            layer, result = publish(mode, folder, inputs, annual, meta, selected)
            selected["layers"].append(layer)
            receipt["climates"][mode] = result
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["seasonal_town_cereal"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "seasonal_town_cereal_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        report = "SEASONAL_TOWN_CEREAL_20261203.md"
        shutil.copyfile(ROOT / "reports" / report, bundle / "reports" / report)
        bundle.rename(output)
    print(output / "seasonal_town_cereal_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve())
