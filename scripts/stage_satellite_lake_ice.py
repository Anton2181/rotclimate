"""Stage Earth satellite lake ice analogues where geography and climate transfer."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from earth_satellite_lake_ice import METHODS, features, find_analogues
from stage_lake_harvest import RADIUS_KM, area_average
from stage_lake_ice_timing import (
    BANDS, COLORS, LABELS, MODES, ROOT, climate_arrays, file_hash, input_receipt,
    load, north_mask, relocate, render_lake_colors, source_layers, surface_months, verified, write_json,
)

LAYER = DIRECTORY = "satellite_lake_ice_analogues"
FREQUENCY_COLORS = ("#e5e3d2", "#a9c5b0", "#70a9aa", "#447f97", "#375875")
FREQUENCY_LABELS = ("Under 20%", "20–under 40%", "40–under 60%", "60–under 80%", "80–100%")
UNSCORED = "#b5b2b9"
VIEWS = {"coverage": "Reference coverage", "any_ice": "At least some ice", "complete_ice": "Complete ice"}
NOTE = (
    "The Earth reference is 22 winters of satellite lake ice status from LI-CCR. "
    "The coverage map compares the 12th closest Earth lake with the Earth geographic holdout range. "
    "The ice maps give the average of recorded Earth analogue frequencies where the coverage check passes. "
    "Nearby land air temperature and lake surface area define similarity. These records concern lake cover, with no inference about ice thickness."
)


def shoreline(lake_ids, fine_land, native_shape, step_km):
    """Find each lake's shore nearest its center, then select nearby climate land cells."""
    at_shore = (lake_ids > 0) & ndi.binary_dilation(fine_land)
    shore_y, shore_x = np.nonzero(at_shore)
    labels = lake_ids[shore_y, shore_x]
    cover = area_average(fine_land, native_shape) >= .5
    land_rows = np.argwhere(cover)
    land_tree = cKDTree((land_rows + .5) * step_km)
    choices, land_sites = [], []
    for label in range(1, int(lake_ids.max()) + 1):
        y, x = np.nonzero(lake_ids == label)
        candidates = np.column_stack((shore_y[labels == label], shore_x[labels == label]))
        if not len(candidates):
            raise ValueError(f"Lake {label} has no mapped adjacent land")
        center = np.array((y.mean(), x.mean()))
        chosen = candidates[np.argmin(np.sum((candidates - center) ** 2, axis=1))]
        shore_km = (chosen + .5) * step_km * np.asarray(native_shape) / np.asarray(fine_land.shape)
        index = land_tree.query_ball_point(shore_km, RADIUS_KM)
        if not len(index):
            raise ValueError(f"Lake {label} has no suitable climate land cells")
        choices.append(chosen)
        land_sites.append(land_rows[index].T)
    return np.asarray(choices), land_sites


def map_layer(target, meta, fine, labels, north, ratios, probabilities):
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)]
    markers = [dict(color="#544753", label="Dashed outline · former steppe target"),
               dict(color="#a3bdcc", label="Generated rivers")]
    bins = np.searchsorted(BANDS, ratios, side="right")
    bins[ratios <= 1.] = 0
    render_lake_colors(target / "coverage.webp", meta, fine["land"], fine["lake"], labels, north,
                       [COLORS[i] for i in bins])
    fields = dict(id=LAYER, label="Satellite lake ice analogues", group="Foraging", kind="categories",
                  file=f"{DIRECTORY}/coverage.webp", items=items + markers, note=NOTE,
                  download=f"{DIRECTORY}/coverage.csv")
    if probabilities is None:
        return fields
    options = [dict(value="coverage", label=VIEWS["coverage"], file=fields["file"], items=fields["items"], note=NOTE,
                    caption="Climate and lake-size analogue distance relative to the Earth cutoff")]
    for key, share in (("any_ice", probabilities[:, 1:].sum(1)), ("complete_ice", probabilities[:, 2])):
        classes = np.searchsorted((.2, .4, .6, .8), share, side="right")
        colors = [FREQUENCY_COLORS[i] if supported else UNSCORED for i, supported in zip(classes, ratios <= 1.)]
        render_lake_colors(target / f"{key}.webp", meta, fine["land"], fine["lake"], labels, north, colors)
        legend = [dict(color=c, label=l) for c, l in zip(FREQUENCY_COLORS, FREQUENCY_LABELS)] + [
            dict(color=UNSCORED, label="Outside Earth reference range"), *markers,
        ]
        options.append(dict(value=key, label=VIEWS[key], file=f"{DIRECTORY}/{key}.webp", items=legend, note=NOTE,
                            caption="Average share of observed winters at the closest Earth lakes"))
    fields["variants"] = dict(label="Ice analogue view", default="coverage", options=options)
    return fields


def summaries(fine, labels, probabilities, covered, area):
    region = north_mask(fine["lake"])
    index = labels[fine["lake"]]
    counts = np.bincount(index)[1:]
    in_region = np.bincount(index, weights=region[fine["lake"]])[1:] / counts
    output = {}
    for name, a in (("Former steppe target", area * in_region), ("Other water", area * (1. - in_region))):
        total, covered_area = a.sum(), np.sum(a * covered)
        block = dict(lake_area_km2=float(total), share_inside_reference_range=float(covered_area / total),
                     support_lakes=int(np.sum(covered & (a > 0))))
        if probabilities is not None and covered_area > 0:
            mean = np.average(probabilities[covered], axis=0, weights=a[covered])
            block["observed_analogues_area_weighted"] = mean.tolist()
        output[name] = block
    return output, in_region


def build(stage, output, earth):
    data, meta, previous = input_receipt(stage)
    old_path = stage / "lake_ice_timing_receipt.json"
    old = load(old_path)
    if old["atlas_sha256"] != previous["combined_atlas_sha256"] or old["river_network"] != previous["generated_river_network"]:
        raise ValueError("Use the paired lake ice coverage stage")
    benchmark = load(earth)
    reference_file = earth.with_suffix(".npz")
    with np.load(reference_file, allow_pickle=False) as g:
        observed, reference = g["observed_frequency"], g["features"]
    mode_key = benchmark["qualifying_model"] or "air_and_area"
    dimensions = METHODS[mode_key]
    cutoff = benchmark["coverage_cutoff"][mode_key]
    fine = source_layers()
    labels, _ = ndi.label(fine["lake"])
    fine_km = meta["mi_per_px"] * 1.609344 * meta["width"] / labels.shape[1]
    area = np.bincount(labels.ravel())[1:] * fine_km ** 2
    shape = tuple(meta["arrays"]["elev"]["shape"])
    coast, land_sites = shoreline(labels, fine["land"], shape, fine_km * labels.shape[1] / shape[1])
    north = north_mask(fine["land"])
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   earlier_lake_ice_sha256=file_hash(old_path), calibration_sha256=file_hash(earth),
                   climate_feature_file_sha256=file_hash(reference_file), producer_sha256=file_hash(Path(__file__)),
                   coverage_model=mode_key, cutoff=cutoff, map_frequency=bool(benchmark["qualifying_model"]), climates={})
    with TemporaryDirectory(prefix="satellite-ice-coverage-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        for mode in MODES:
            relative = Path() if mode == "raw" else Path("corrected")
            selected = meta if mode == "raw" else meta["corrected_climate"]
            verified(data / relative / "atlas.bin", previous["climate_inputs"][mode]["climate_sha256"])
            t, _, _, _ = surface_months(meta | selected, climate_arrays(data / relative, selected))
            monthly = np.stack([t[:, y, x].mean(1) for y, x in land_sites])
            extrema = np.column_stack((monthly.min(1), monthly.max(1)))
            estimated, distance = find_analogues(reference[:, :dimensions], observed, features(extrema, area)[:, :dimensions])
            ratios, covered = distance / cutoff, distance <= cutoff
            probabilities = estimated if receipt["map_frequency"] else None
            target = atlas / "data" / relative / DIRECTORY
            target.mkdir()
            layer = map_layer(target, meta, fine, labels, north, ratios, probabilities)
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            stats, part = summaries(fine, labels, probabilities, covered, area)
            share = np.where((covered & receipt["map_frequency"])[:, None], estimated, np.nan)
            table = np.column_stack((np.arange(1, len(area) + 1), coast, area, part, extrema, ratios, covered, share))
            names = ("lake_id", "shore_row", "shore_column", "area_km2", "share_in_former_steppe_target",
                     "coldest_month_c", "warmest_month_c", "distance_over_reference_range", "inside_reference_range",
                     "analogue_open_water_frequency", "analogue_partial_ice_frequency", "analogue_complete_ice_frequency")
            np.savetxt(target / "coverage.csv", table, delimiter=",", comments="",
                       header=",".join(names), fmt=("%d", "%d", "%d", *(["%.9g"] * (len(names) - 3))))
            receipt["climates"][mode] = dict(lakes=len(area), lakes_in_reference_range=int(covered.sum()), areas=stats,
                                            atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})
        write_json(atlas / "data/atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["satellite_lake_ice"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "satellite_lake_ice_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "satellite_lake_ice_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve(), args.earth.resolve())
