"""Use observed Finnish catch timing to test seasonal lake-fish storage."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageColor, ImageDraw
from scipy import ndimage as ndi

from stage_lake_harvest import (
    MODES, RATES, ROOT, area_average, file_hash, input_receipt,
    lake_footprint, land_average, load, north_mask, outline, relocate, source_layers, verified, write_json,
)
from harvest.export import climate_arrays, surface_months
from harvest.food_stocks import minimum_zero_loss_capacity, periodic_food_year

LAYER = DIRECTORY = "seasonal_lake_catch"
LUKE = "https://statdb.luke.fi/PxWeb/pxweb/en/LUKE/LUKE__kal__kausis/0800_kausis.px/"
LUKE_API = "https://statdb.luke.fi/PxWeb/api/v1/en/LUKE/kal/kausis/0800_kausis.px"
SOURCE_SHA256 = "e033b6758b9c4c551184e22d08b821ed5beb1171af8e73e459d30927ed18b7ec"
YEARS = tuple(range(2016, 2026))
MONTH_KEYS = tuple(f"M{i:02d}" for i in range(1, 13))
SPECIES = {"all": "LJ_YHT", "vendace": "FVE", "burbot": "FBU"}
COLORS = ("#efe5c9", "#d0cd9d", "#8fb6a3", "#559798", "#396f86", "#364d77")
VARIANTS = {
    "recorded": ("Finnish catch timing", (1, 10, 25, 50, 100),
                 ("Under 1", "1–under 10", "10–under 25", "25–under 50", "50–under 100", "100 or more")),
    "freezing": ("No catch in freezing-air months", (1, 10, 25, 50, 100),
                 ("Under 1", "1–under 10", "10–under 25", "25–under 50", "50–under 100", "100 or more")),
    "fraction": ("Share to store · freezing-air case", (.1, .2, .3, .4, .5),
                 ("Under 10%", "10–under 20%", "20–under 30%", "30–under 40%", "40–under 50%", "50% or more")),
}
NOTE = (
    "Peak catch to hold in a lossless store to eat the same fish ration each month. "
    "The Finnish profile averages monthly shares of commercial inland catch from 2016 to 2020. "
    "The freezing-air scenario skips months at or below 0°C in source lake pixels and redistributes "
    "the same annual catch among the other months. A lake's air temperature cannot tell whether people "
    "can fish through its ice. Grey shows places without an allocated lake catch. "
    "Storage is stated as whole-fish wet-weight equivalent. Real preservation would reduce edible yield."
)


def catch_calendar(path):
    source = load(verified(path, SOURCE_SHA256))
    if [v["code"] for v in source["columns"]] != ["A", "M_KAL", "LJ", "KGT"]:
        raise ValueError("The published record must give monthly catch in thousands of kg")
    by_key = {tuple(row["key"]): float(row["values"][0]) for row in source["data"]}
    if len(by_key) != len(YEARS) * (1 + len(MONTH_KEYS)) * len(SPECIES):
        raise ValueError("Expected complete unique month and annual observations for each species")
    result = {}
    for group, code in SPECIES.items():
        months = np.array([[by_key[str(year), month, code] for month in MONTH_KEYS] for year in YEARS])
        totals = np.array([by_key[str(year), "M_YHT", code] for year in YEARS])
        if not np.isfinite(months).all() or np.any(months < 0) or np.any(totals <= 0) or np.any(abs(months.sum(1) - totals) > 6.5):
            raise ValueError(f"{group} has negative, missing or irreconcilable catch")
        observed = months / months.sum(axis=1, keepdims=True)
        fitted = observed[:5].mean(axis=0)
        holdout = observed[5:]
        # Half L1 is the annual catch share that must move to other months.
        score = (np.abs(holdout - fitted).sum(axis=1) / 2.)
        uniform_score = np.abs(holdout - 1 / 12).sum(axis=1) / 2.
        result[group] = dict(months_2016_to_2025_thousand_kg=months.tolist(), totals_thousand_kg=totals.tolist(),
                             reference_profile=fitted.tolist(), holdout_mean_profile=holdout.mean(axis=0).tolist(),
                             holdout_shift_fraction=score.tolist(), holdout_uniform_shift_fraction=uniform_score.tolist())
    return result


def floor_for_storage(monthly):
    annual = monthly.sum(axis=0)
    need = np.broadcast_to(annual / 12., monthly.shape)
    threshold = minimum_zero_loss_capacity(monthly, need)
    year = periodic_food_year(monthly, need, threshold)
    np.testing.assert_allclose(year.unmet, np.zeros_like(annual), atol=1e-6, rtol=0.)
    return threshold


def freezing_schedule(mode, data, meta, fine_land, lake, assigned, shape, annual, profile, cell_km):
    selected = meta if mode == "raw" else meta["corrected_climate"]
    folder = data if mode == "raw" else data / "corrected"
    temperature, _, _, _ = surface_months(meta | selected, climate_arrays(folder, selected))
    y, x = np.nonzero(assigned)
    climate_coords = ((y + .5) * temperature.shape[1] / fine_land.shape[0] - .5,
                      (x + .5) * temperature.shape[2] / fine_land.shape[1] - .5)
    temperature_at_source = np.stack([
        ndi.map_coordinates(month, climate_coords, order=1, mode="nearest") for month in temperature
    ])
    weights = (temperature_at_source > 0) * profile[:, None]
    available = weights.sum(axis=0)
    if np.any(available <= 0):
        raise ValueError(f"{mode} has accessible lake pixels without any permitted catch month")
    weights /= available
    output = np.empty((12, *shape), float)
    source_weight = np.zeros_like(fine_land, dtype=float)
    for i, month in enumerate(weights):
        source_weight[y, x] = month
        receiving, _ = lake_footprint(fine_land, lake, cell_km, source_weight=source_weight)
        output[i] = land_average(receiving, fine_land, shape) * (100. * RATES["finland"][0])
    np.testing.assert_allclose(output.sum(axis=0), annual, rtol=2e-10, atol=2e-10)
    return output, int(np.sum(np.any(temperature_at_source <= 0, axis=0)))


def maps(folder, meta, fine_land, north, supported, fields):
    size = meta["width"], meta["height"]
    physical = np.asarray(Image.fromarray(fine_land).resize(size, Image.Resampling.NEAREST))
    y, x = np.nonzero(ndi.binary_dilation(outline(north, physical, size)) & physical)
    dash = (x + y) % 12 < 7
    colors = np.array([ImageColor.getrgb(c) for c in (*COLORS, "#e1dacd")], np.uint8)
    options = []
    for key, (title, cut, labels) in VARIANTS.items():
        bins = np.full(supported.shape, len(COLORS), np.uint8)
        bins[supported] = np.searchsorted(cut, fields[key][supported], side="right")
        rendered = colors[np.asarray(Image.fromarray(bins).resize(size, Image.Resampling.NEAREST))]
        rendered[~physical] = [207, 225, 238]
        image = Image.fromarray(rendered)
        pen = ImageDraw.Draw(image)
        for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
            pen.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
        pen.point(list(zip(x[dash], y[dash])), fill="#544753")
        image.save(folder / f"{key}.webp", lossless=True)
        items = [dict(color=c, label=l) for c, l in zip(COLORS, labels)] + [
            dict(color="#e1dacd", label="No allocated lake catch"),
            dict(color="#544753", label="Dashed outline · former steppe target"),
            dict(color="#a3bdcc", label="Generated rivers"),
        ]
        caption = "Share of annual allocated lake catch" if key == "fraction" else "Peak storage · kg wet equivalent/km² of land"
        options.append(dict(value=key, label=title, file=f"{DIRECTORY}/{key}.webp", items=items, note=NOTE, caption=caption))
    default = options[0]
    return dict(id=LAYER, label="Seasonal lake catch and storage", group="Foraging", kind="categories",
                file=default["file"], items=default["items"], note=NOTE, download=f"{DIRECTORY}/lake_catch_storage.csv",
                variants=dict(label="Harvest calendar", default=default["value"], options=options))


def summary(fields, annual, land_area, north, supported):
    result = {}
    for name, within in (("Former steppe target", north), ("Other land", ~north)):
        select = within & supported
        kg = np.sum(annual[select] * land_area[select])
        result[name] = dict(receiving_cells=int(select.sum()), annual_catch_kg=float(kg),
                            **{f"catch_weighted_{key}_storage_fraction":
                               float(np.sum(fields[key][select] * land_area[select]) / kg)
                               for key in ("recorded", "freezing")})
    return result


def build(stage, output, source):
    data, meta, prior = input_receipt(stage)
    lake_book_path = stage / "lake_harvest_receipt.json"
    lakes = load(lake_book_path)
    if (lakes["atlas_sha256"] != prior["combined_atlas_sha256"]
            or lakes["river_network"] != prior["generated_river_network"]):
        raise ValueError("Use the paired lake-harvest stage and its generated river network")
    calendar = catch_calendar(source)
    profile = np.array(calendar["all"]["reference_profile"])
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    source_geometry = source_layers()
    fine, lake = source_geometry["land"], source_geometry["lake"]
    cell_km = meta["mi_per_px"] * 1.609344 * meta["width"] / fine.shape[1]
    spatial, assigned = lake_footprint(fine, lake, cell_km)
    shape = tuple(load(data / meta["foraging"]["metadata"])["shape"])
    land_area = area_average(fine, shape) * fine.size / np.prod(shape) * cell_km ** 2
    land = land_area > 0
    north = north_mask(land)
    annual = land_average(spatial, fine, shape) * (100. * RATES["finland"][0])
    supported = annual > 0
    inherited = file_hash(data / "lake_harvest/lake_harvest.csv")
    if inherited != lakes["climates"]["raw"]["atlas_artifacts"]["lake_harvest.csv"]:
        raise ValueError("The earlier lake allocation table differs from its receipt")
    earlier = np.loadtxt(data / "lake_harvest/lake_harvest.csv", delimiter=",", skiprows=1, usecols=(0, 1, 6))
    np.testing.assert_array_equal(earlier[:, :2], np.argwhere(land))
    np.testing.assert_allclose(earlier[:, 2], annual[land], rtol=6e-10, atol=1e-9)
    recorded = floor_for_storage(profile[:, None, None] * annual)
    receipt = dict(source_atlas_sha256=prior["combined_atlas_sha256"], river_network=prior["generated_river_network"],
                   producer_sha256=file_hash(Path(__file__)), lake_harvest_sha256=file_hash(lake_book_path),
                   raw_luke_response_sha256=SOURCE_SHA256, source_url=LUKE, source_api=LUKE_API,
                   training_years=YEARS[:5], test_years=YEARS[5:], calendar=calendar, climates={})
    with TemporaryDirectory(prefix="seasonal-lake-catch-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            target = atlas / "data" / folder.relative_to(data) / DIRECTORY
            target.mkdir()
            verified(folder / "atlas.bin", prior["climate_inputs"][mode]["climate_sha256"])
            monthly, frozen_sources = freezing_schedule(mode, data, meta, fine, lake, assigned, shape, annual, profile, cell_km)
            limited = floor_for_storage(monthly)
            fraction = np.divide(limited, annual, out=np.full_like(annual, np.nan), where=supported)
            fields = dict(recorded=recorded, freezing=limited, fraction=fraction)
            layer = maps(target, meta, fine, north, supported, fields)
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            table = np.column_stack((*np.nonzero(land), north[land], annual[land], recorded[land], limited[land],
                                     fraction[land], *(m[land] for m in monthly)))
            header = ("row", "column", "former_steppe_target", "annual_catch_kg_km2_year",
                      "recorded_minimum_store_kg_km2", "freezing_minimum_store_kg_km2",
                      "freezing_share_of_annual_catch", *(f"freezing_month_{i:02d}_catch_kg_km2" for i in range(1, 13)))
            np.savetxt(target / "lake_catch_storage.csv", table, delimiter=",", comments="",
                       header=",".join(header), fmt=("%d", "%d", "%d", *(["%.10g"] * (len(header) - 3))))
            receipt["climates"][mode] = dict(land_cells=int(land.sum()), lake_source_cells_with_freezing_air=frozen_sources,
                                            total_allocated_lake_source_cells=int(assigned.sum()),
                                            summaries=summary(fields, annual, land_area, north, supported),
                                            atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})
        write_json(atlas / "data/atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        prior["combined_atlas_sha256"] = receipt["atlas_sha256"]
        prior["seasonal_lake_catch"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", prior)
        write_json(bundle / "seasonal_lake_catch_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "seasonal_lake_catch_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve(), args.source.resolve())
