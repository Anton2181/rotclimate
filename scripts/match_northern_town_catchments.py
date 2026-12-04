"""Measure northern town catchments against climate and terrain analogues."""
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
from scipy.optimize import linear_sum_assignment

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from harvest.export import climate_arrays, surface_months
from local_benchmark_protocol import file_hash, write_json
from rotclimate.river_network import from_metadata
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load
from stage_seasonal_town_cereal import verified
from stage_town_catchments import SCENARIOS

TERRAIN = {
    "latitude_deg": 4.,
    "elevation_m": 400.,
    "relief_15km_m": 350.,
    "distance_water_km": 100.,
    "distance_large_river_km": 35.,
}
CLIMATE = {
    "coldest_month_c": 5.,
    "degree_days_above_5c": 900.,
    "log_annual_rain": np.log(2.),
}
DESIGNS = {
    "terrain": (TERRAIN, 1., False),
    "climate": ({**TERRAIN, **CLIMATE}, 1., False),
    "strict_climate": ({**TERRAIN, **CLIMATE}, .75, False),
    "same_roster": ({**TERRAIN, **CLIMATE}, 1., True),
}
METRICS = ("people", "towns", "cereal")
BUDGETS = (2, 4)
RELIEF_RADIUS_KM = 15.
WATER_CEILINGS_KM = (250., 70.)
LAYER = "town_matched_catchments"
MAP_DESIGN = "same_roster"
MAP_DAYS = 4
RATIO_EDGES = (.5, .8, 1.25, 2.)
COLORS = ("#6b385e", "#c67366", "#7d806e", "#4b8b8b", "#21645b")
LEGEND = ("Under ½", "½ to under 0.8×", "0.8× to under 1.25×", "1.25× to under 2×", "2× or more")
NOTE = (
    "Northern town dots show the ratio of reachable residents to their matched comparison town. Outlined circles "
    "mark those comparison towns. Pairs have similar latitude, terrain, water access and climate, and share the same "
    "origin in the town inventory. Every match uses a different comparison town. The study-area outline is used "
    "only to form the comparison groups. All travel uses the generated rivers. The CSV includes all four "
    "matching designs, two transport scenarios and two travel budgets. The comparison measures access to people."
)


def covariates(data, meta, selected, land, nodes):
    arrays = climate_arrays(data, selected)
    elevation = arrays["elev"].astype(float)
    temperature, rain, _, latitude = surface_months(meta | selected, arrays)
    cell_km = meta["width"] / land.shape[1] * meta["mi_per_px"] * 1.609344
    radius = int(np.ceil(RELIEF_RADIUS_KM / cell_km))
    y, x = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    disk = np.hypot(y, x) * cell_km <= RELIEF_RADIUS_KM
    low = ndi.minimum_filter(np.where(land, elevation, np.inf), footprint=disk, mode="constant", cval=np.inf)
    high = ndi.maximum_filter(np.where(land, elevation, -np.inf), footprint=disk, mode="constant", cval=-np.inf)
    river = from_metadata(meta, land.shape).large
    standing_water = ndi.distance_transform_edt(land) * cell_km
    channel_distance = ndi.distance_transform_edt(~river) * cell_km if river.any() else np.full(land.shape, np.inf)
    fields = {
        "latitude_deg": latitude,
        "elevation_m": elevation,
        "relief_15km_m": np.subtract(high, low, out=np.zeros_like(high), where=land),
        "distance_water_km": np.minimum(standing_water, WATER_CEILINGS_KM[0]),
        "distance_large_river_km": np.minimum(channel_distance, WATER_CEILINGS_KM[1]),
        "coldest_month_c": temperature.min(0),
        "degree_days_above_5c": np.maximum(temperature - 5, 0).sum(0) * (365 / 12),
        "log_annual_rain": np.log1p(rain.sum(0)),
    }
    return {name: values.ravel()[nodes] for name, values in fields.items()}, elevation, cell_km


def assign_pairs(features, northern, limits, same_class=None):
    """Match as many northern towns as possible before minimizing feature gaps."""
    columns = np.stack([features[name] / limit for name, limit in limits.items()], axis=1)
    if not np.isfinite(columns).all():
        raise ValueError("Town matching requires finite features and positive scales")
    north, other = np.flatnonzero(northern), np.flatnonzero(~northern)
    gaps = np.abs(columns[north, None] - columns[other])
    allowed = (gaps <= 1 + 1e-12).all(2)
    if same_class is not None:
        allowed &= same_class[north, None] == same_class[other]
    costs = (gaps ** 2).mean(2)
    penalty = len(north) + 1
    matrix = np.concatenate((np.where(allowed, costs, 2 * penalty),
                             np.full((len(north), len(north)), penalty)), axis=1)
    row, col = linear_sum_assignment(matrix)
    real = col < len(other)
    if not allowed[row[real], col[real]].all():
        raise ValueError("An ineligible control was selected")
    return north[row[real]], other[col[real]], allowed.sum(1)


def distribution(values):
    if not len(values):
        return None
    return dict(median=float(np.median(values)), p90=float(np.quantile(values, .9)),
                max=float(np.max(values)))


def analyze(grid, northern, features, sites, cell_km, output):
    results = {}
    raw_north, raw_other = np.flatnonzero(northern), np.flatnonzero(~northern)
    marked = np.array([s["marked"] for s in sites])
    with (output / "pairs.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        fixed = ("design", "north_id", "north_name", "north_row", "north_column",
                 "north_marked", "control_id", "control_name", "control_row", "control_column", "control_marked",
                 "distance_between_towns_km")
        feature_cols = tuple(f"{side}_{field}" for field in features for side in ("north", "control"))
        fixed += feature_cols
        writer.writerow((*fixed, "transport", "days_each_way", "north_people", "control_people",
                         "north_other_towns", "control_other_towns", "north_marketable_cereal_person_years",
                         "control_marketable_cereal_person_years"))
        for name, (scales, scale_factor, same_roster) in DESIGNS.items():
            limits = {key: value * scale_factor for key, value in scales.items()}
            a, b, candidates = assign_pairs(features, northern, limits, marked if same_roster else None)
            distances = np.array([np.hypot(sites[i]["row"] - sites[j]["row"], sites[i]["column"] - sites[j]["column"])
                                  * cell_km for i, j in zip(a, b)])
            summary = dict(paired=int(len(a)), any_eligible=int((candidates > 0).sum()),
                           north_marked=int(marked[a].sum()), control_marked=int(marked[b].sum()),
                           candidate_counts=distribution(candidates), separation_km=distribution(distances),
                           balance={k: dict(
                               north_median=float(np.median(v[a])) if len(a) else None,
                               control_median=float(np.median(v[b])) if len(b) else None,
                               gap=distribution(np.abs(v[a] - v[b]))) for k, v in features.items()},
                           outcomes={})
            for transport in SCENARIOS:
                for days in BUDGETS:
                    key = f"{transport}_{days}"
                    fields = {metric: grid[f"{key}_{metric}"] for metric in METRICS}
                    common = {
                        field: dict(north=distribution(v[a]), control=distribution(v[b]),
                                    unmatched_north=distribution(v[raw_north]), unmatched_other=distribution(v[raw_other]),
                                    paired_delta=distribution(v[a] - v[b]), north_larger=int((v[a] > v[b]).sum()),
                                    equal=int((v[a] == v[b]).sum()))
                        for field, v in fields.items()
                    }
                    summary["outcomes"][key] = common
                    for i, j, distance in zip(a, b, distances):
                        towns = tuple(sites[t][k] for t in (i, j) for k in ("id", "name", "row", "column", "marked"))
                        pair_features = tuple(features[k][t] for k in features for t in (i, j))
                        writer.writerow((name, *towns, distance, *pair_features, transport, days,
                                         *(fields[m][t] for m in METRICS for t in (i, j))))
            results[name] = dict(summary, limits=limits, match_roster_class=same_roster,
                                 pairs=np.column_stack((a, b)).tolist())
    return results


def inputs(stage):
    _, meta, receipt = input_receipt(stage)
    catchment_receipt = stage / "town_catchments_receipt.json"
    catchments = load(catchment_receipt)
    seasonal = load(stage / "seasonal_town_cereal_receipt.json")
    if (catchments["river_network"] != receipt["generated_river_network"]
            or seasonal["atlas_sha256"] != receipt["combined_atlas_sha256"]
            or catchments["atlas_sha256"] != seasonal["source_atlas_sha256"]
            or file_hash(catchment_receipt) != seasonal["source_catchments_sha256"]):
        raise ValueError("Use the paired seasonal and town catchment stage")
    return meta, receipt, catchments, catchment_receipt


def mode_results(stage, data, meta, catchments, mode, output):
    sources = catchments["climates"][mode]
    selected = meta if mode == "raw" else meta["corrected_climate"]
    folder = data if mode == "raw" else data / "corrected"
    paths = dict(
        catchments=verified(stage / f"output/generated_town_catchments/catchments_{mode}.npz",
                            sources["artifacts"]["catchments.npz"]),
        sites=verified(stage / f"output/generated_river_settlements/placed_{mode}_sites.json",
                       sources["inputs"]["settlement_inventory"]["sites.json"]),
        climate=verified(folder / "atlas.bin", sources["inputs"]["files"]["atlas.bin"]),
    )
    sites = load(paths["sites"])["sites"]
    with np.load(paths["catchments"], allow_pickle=False) as grid:
        land, nodes, north = (grid[k] for k in ("land", "nodes", "north"))
        np.testing.assert_array_equal(nodes, [s["node"] for s in sites])
        features, elevation, cell_km = covariates(folder, meta, selected, land, nodes)
        northern = north.ravel()[nodes]
        results = analyze(grid, northern, features, sites, cell_km, output)
        layer = render(output, mode, meta, land, north, elevation, nodes, northern, grid, results[MAP_DESIGN])
    return dict(inputs={k: file_hash(p) for k, p in paths.items()}, towns=len(nodes),
                former_steppe_towns=int(northern.sum()), designs=results), layer


def render(output, mode, meta, land, north, elevation, nodes, northern, grid, design):
    a, b = np.asarray(design["pairs"], int).reshape(-1, 2).T
    rgb, land_up, size = background(land, elevation, meta)
    north_up = np.asarray(Image.fromarray(north).resize(size, Image.Resampling.NEAREST))
    rgb[land_up] = .42 * rgb[land_up] + .58 * np.array([.96, .93, .86])
    rgb[north_up] = .72 * rgb[north_up] + .28 * np.array([.79, .76, .83])
    edge = ndi.binary_dilation(outline(north, land_up, size)) & land_up
    base = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
    draw = ImageDraw.Draw(base)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    draw.point(list(zip(x[dash], y[dash])), fill="#544753")
    rows, cols = np.unravel_index(nodes, land.shape)
    x, y = (cols + .5) * size[0] / land.shape[1], (rows + .5) * size[1] / land.shape[0]

    def dot(index, radius, fill, border):
        cx, cy = x[index], y[index]
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=fill, outline=border, width=2)

    matched = np.zeros(len(nodes), bool)
    matched[a] = True
    missing = np.flatnonzero(northern & ~matched)
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LEGEND)]
    if len(missing):
        items.append(dict(color="#b3aaa4", label="Northern town without a match"))
    items.extend([dict(color="#43413e", label="Outlined circles · comparison towns"),
                  dict(color="#544753", label="Dashed outline · former steppe target"),
                  dict(color="#a3bdcc", label="Generated rivers")])
    options = []
    for scenario, label in SCENARIOS.items():
        image = base.copy()
        draw = ImageDraw.Draw(image)
        for i in b:
            dot(i, 4.7, None, "#43413e")
        for i in missing:
            dot(i, 4.3, "#b3aaa4", "#faf6ea")
        people = grid[f"{scenario}_{MAP_DAYS}_people"]
        if np.any(people <= 0):
            raise ValueError("Each catchment must include modeled residents")
        classes = np.searchsorted(RATIO_EDGES, people[a] / people[b], side="right")
        for i, index in zip(a, classes):
            dot(i, 5.3, COLORS[index], "#faf6ea")
        filename = f"{scenario}.webp"
        image.save(output / filename, lossless=True)
        options.append(dict(value=scenario, label=label, file=f"matched_catchments/{filename}", items=items,
                            caption=f"Catchment population relative to each matched town · {MAP_DAYS} days each way",
                            note=NOTE))
    layer = dict(id=LAYER, label="Comparable town catchments", group="Administration", kind="categories",
                 items=items, file=options[0]["file"], note=NOTE, download="matched_catchments/pairs.csv",
                 variants=dict(label="Transport", default=options[0]["value"], options=options))
    return relocate(layer) if mode == "corrected" else layer


def build(stage, output):
    meta, previous, catchments, catchment_path = inputs(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   source_catchments_sha256=file_hash(catchment_path), producer_sha256=file_hash(Path(__file__)),
                   relief_radius_km=RELIEF_RADIUS_KM, clipped_water_distances_km=WATER_CEILINGS_KM,
                   rendered_design=MAP_DESIGN, rendered_days_each_way=MAP_DAYS, climates={})
    with TemporaryDirectory(prefix="matched-catchments-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = (data if mode == "raw" else data / "corrected") / "matched_catchments"
            folder.mkdir()
            result, layer = mode_results(stage, data, meta, catchments, mode, folder)
            result["atlas_artifacts"] = {p.name: file_hash(p) for p in sorted(folder.iterdir())}
            receipt["climates"][mode] = result
            selected["layers"].append(layer)
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["matched_town_catchments"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "matched_town_catchments.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "matched_town_catchments.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve())
