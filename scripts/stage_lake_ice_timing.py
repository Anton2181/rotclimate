"""Stage Earth-tested ice dates with a local climate-analogue coverage check."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageColor, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from earth_lake_ice_timing import daily_climate, degree_days, temp_sums
from stage_lake_harvest import MODES, ROOT, file_hash, input_receipt, load, north_mask, outline, relocate, source_layers, verified, write_json
from harvest.export import climate_arrays, surface_months

LAYER = DIRECTORY = "lake_ice_analogue_coverage"
COLORS = ("#2c797b", "#c5b16b", "#d59966", "#b57361", "#965b70", "#604c70")
BANDS = (1., 1.25, 1.5, 2., 3.)
LABELS = ("Within Earth reference range", "Over 1 to under 1.25×", "1.25 to under 1.5×",
          "1.5 to under 2×", "2 to under 3×", "3× reference distance or more")
NOTE = (
    "The comparison uses the coldest and warmest monthly mean air temperatures at each lake. "
    "The colors show the distance to the fifth closest Earth lake site, divided by the 90th percentile "
    "of that distance in Earth geographic holdouts. Values through one fall within the reference climate range. "
    "The Earth cohort consists of lakes with repeated observed freeze-up and breakup dates. "
    "The download includes the temperatures and climate distance for each mapped lake."
)
NEIGHBORS = 5


def analogue_support(path):
    with np.load(path, allow_pickle=False) as g:
        monthly, region = g["monthly_climate"], g["region"]
    feature = np.column_stack((monthly.min(0), monthly.max(0)))
    distances = np.zeros(len(region))
    for location in np.unique(region):
        test = region == location
        distances[test] = cKDTree(feature[~test]).query(feature[test], k=NEIGHBORS)[0][:, -1]
    return cKDTree(feature), float(np.quantile(distances, .9))


def render_lake_colors(path, meta, fine_land, lake, labels, north, colors):
    size = meta["width"], meta["height"]
    physical = np.asarray(Image.fromarray(fine_land).resize(size, Image.Resampling.NEAREST))
    lake_up = np.asarray(Image.fromarray(lake).resize(size, Image.Resampling.NEAREST))
    label_up = np.asarray(Image.fromarray(labels.astype(np.int32)).resize(size, Image.Resampling.NEAREST))
    y, x = np.nonzero(ndi.binary_dilation(outline(north, physical, size)) & physical)
    dash = (x + y) % 12 < 7
    paints = np.array([ImageColor.getrgb(color) for color in colors], np.uint8)
    raster = np.full((*physical.shape, 3), (207, 225, 238), dtype=np.uint8)
    raster[physical] = (231, 220, 193)
    raster[lake_up] = paints[label_up[lake_up] - 1]
    image = Image.fromarray(raster)
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
    draw.point(list(zip(x[dash], y[dash])), fill="#544753")
    image.save(path, lossless=True)


def map_layer(target, meta, fine_land, lake, labels, north, distance_ratio):
    colors = np.searchsorted(BANDS, distance_ratio, side="right")
    colors[distance_ratio <= 1.] = 0
    paint = [COLORS[i] for i in colors]
    render_lake_colors(target / "coverage.webp", meta, fine_land, lake, labels, north, paint)
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#544753", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    return dict(id=LAYER, label="Lake ice climate coverage", group="Foraging", kind="categories",
                file=f"{DIRECTORY}/coverage.webp", items=items, note=NOTE, download=f"{DIRECTORY}/coverage.csv")


def publish(data, meta, mode, fine, labels, calibration, tree, cutoff, target):
    selected = meta if mode == "raw" else meta["corrected_climate"]
    folder = data if mode == "raw" else data / "corrected"
    t, _, _, _ = surface_months(meta | selected, climate_arrays(folder, selected))
    y, x = np.nonzero(fine["lake"])
    ny, nx = fine["land"].shape
    points = ((y + .5) * t.shape[1] / ny - .5, (x + .5) * t.shape[2] / nx - .5)
    lake_ids = labels[y, x]
    cells = np.bincount(lake_ids)[1:]
    monthly = np.stack([
        np.bincount(lake_ids, weights=ndi.map_coordinates(month, points, order=1, mode="nearest"))[1:] / cells
        for month in t
    ])
    extent = np.column_stack((monthly.min(0), monthly.max(0)))
    distance = tree.query(extent, k=NEIGHBORS)[0][:, -1]
    support = distance <= cutoff
    dates = degree_days(temp_sums(daily_climate(monthly)), calibration["final_thresholds_degree_days"])
    dates[~support] = np.nan
    north = north_mask(fine["land"])
    part = north_mask(fine["lake"])
    cell_km = meta["mi_per_px"] * 1.609344 * meta["width"] / nx
    north_cells = np.bincount(lake_ids, weights=part[y, x], minlength=len(cells) + 1)[1:]
    center_y, center_x = (np.bincount(lake_ids, weights=value, minlength=len(cells) + 1)[1:] / cells for value in (y, x))
    valid = np.isfinite(dates).all(1)
    total = np.sum(cells)
    in_region = {}
    for name, count in (("Former steppe target", north_cells), ("Other water", cells - north_cells)):
        qty = count.sum()
        scored = count[valid].sum()
        in_region[name] = dict(lake_area_km2=float(qty * cell_km ** 2),
                               area_in_climate_range=float(count[support].sum() / qty),
                               area_with_ice_dates=float(scored / qty),
                               mean_ice_days_on_scored_area=float(np.average(np.diff(dates[valid], axis=1).ravel(),
                                                                             weights=count[valid])) if scored else None)
    layer = map_layer(target, meta, fine["land"], fine["lake"], labels, north, distance / cutoff)
    table = np.column_stack((np.arange(1, len(cells) + 1), center_y, center_x, cells * cell_km ** 2,
                             north_cells / cells, extent, distance, distance / cutoff, support, dates, np.diff(dates, axis=1)))
    header = ("lake_id", "row_center", "column_center", "area_km2", "share_in_former_steppe_target",
              "coldest_month_c", "warmest_month_c", "fifth_climate_neighbor_distance_c",
              "distance_over_reference_range", "inside_reference_climate_range", "freeze_up_days_from_august_1",
              "breakup_days_from_august_1", "ice_days")
    np.savetxt(target / "coverage.csv", table, delimiter=",", comments="",
               header=",".join(header), fmt=("%d", *(["%.9g"] * (len(header) - 1))))
    return layer, dict(lakes=len(cells), lakes_in_reference_range=int(support.sum()), lakes_with_ice_dates=int(valid.sum()),
                       lake_area_km2=float(total * cell_km ** 2), area_with_ice_dates=float(cells[valid].sum() / total),
                       areas=in_region, atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})


def build(stage, output, earth):
    data, meta, previous = input_receipt(stage)
    prior_path = stage / "seasonal_lake_catch_receipt.json"
    prior = load(prior_path)
    if (prior["atlas_sha256"] != previous["combined_atlas_sha256"]
            or prior["river_network"] != previous["generated_river_network"]):
        raise ValueError("Use the paired seasonal lake catch stage")
    calibration = load(earth)
    if not calibration["atlas_gate_passed"]:
        raise ValueError("The Earth timing model did not qualify for an atlas layer")
    feature_path = earth.with_suffix(".npz")
    tree, cutoff = analogue_support(feature_path)
    fine = source_layers()
    labels, _ = ndi.label(fine["lake"])
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    result = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                  seasonal_lake_catch_sha256=file_hash(prior_path), calibration_sha256=file_hash(earth),
                  climate_feature_file_sha256=file_hash(feature_path), producer_sha256=file_hash(Path(__file__)),
                  analogy_neighbors=NEIGHBORS, climate_cutoff_c=cutoff, climates={})
    with TemporaryDirectory(prefix="lake-ice-timing-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        for mode in MODES:
            relative = Path() if mode == "raw" else Path("corrected")
            verified(data / relative / "atlas.bin", previous["climate_inputs"][mode]["climate_sha256"])
            target = atlas / "data" / relative / DIRECTORY
            target.mkdir()
            layer, result["climates"][mode] = publish(data, meta, mode, fine, labels, calibration, tree, cutoff, target)
            selected = meta if mode == "raw" else meta["corrected_climate"]
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
        write_json(atlas / "data/atlas.json", meta)
        result["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        previous["combined_atlas_sha256"] = result["atlas_sha256"]
        previous["lake_ice_timing"] = {m: r["atlas_artifacts"] for m, r in result["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "lake_ice_timing_receipt.json", result)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "lake_ice_timing_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve(), args.earth.resolve())
