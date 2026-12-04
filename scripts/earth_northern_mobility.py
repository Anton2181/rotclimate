"""Test geographically held-out mobility frequencies from Earth climate analogues."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from earth_hierarchy_settlement_scale import GEOGRAPHY, metrics
from local_benchmark_protocol import file_hash, write_json

PLAN = ROOT / "calibration/earth_northern_mobility_20261203/plan.json"
VARIABLES = ("EA004", "EA005", "EA030")
CLASSES = ("mobile_livestock", "mobile_other", "settled_crops", "other_residence")
SCALES = np.array([5., 5., np.log(2.), np.log(2.)])
NEIGHBORS = 24
MAX_WATER_KM = 500.
EARTH_RADIUS_KM = 6371.
STEP = 1 / 6


def checked_directory(directory, hashes):
    for name, expected in hashes.items():
        if file_hash(directory / name) != expected:
            raise ValueError(f"{name} differs from its pinned source ID")


def observations(folder):
    with (folder / "codes.csv").open(newline="", encoding="utf-8") as file:
        code = {r["ID"]: int(r["ord"]) for r in csv.DictReader(file) if r["Var_ID"] in VARIABLES}
    with (folder / "societies.csv").open(newline="", encoding="utf-8") as file:
        sites = {r["ID"]: r for r in csv.DictReader(file)}
    geography = {area: macro for macro, areas in GEOGRAPHY.items() for area in areas}
    if set(geography) != {row["region"] for row in sites.values()}:
        raise ValueError("The study partition must cover the exact ethnographic regions")
    ratings = defaultdict(lambda: defaultdict(set))
    with (folder / "data.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            field = row["Var_ID"]
            if field not in VARIABLES:
                continue
            value = code.get(row["Code_ID"], -1)
            lower, upper = (1, 8) if field == "EA030" else (0, 9)
            if lower <= value <= upper:
                ratings[row["Soc_ID"]][field].add((value, row["year"].strip(),
                                                  " ".join(row["sub_case"].casefold().split())))
    accepted, reasons = [], Counter()
    for key, row in sites.items():
        r = ratings[key]
        if any(len(r[field]) != 1 for field in VARIABLES):
            reasons["missing_or_ambiguous_value"] += 1
            continue
        values, dates, subcases = zip(*(next(iter(r[field])) for field in VARIABLES))
        if not all(date.isdigit() for date in dates):
            reasons["missing_or_inexact_year"] += 1
            continue
        year = int(dates[-1])
        if not 1500 <= year <= 1970 or any(abs(int(date) - year) > 25 for date in dates):
            reasons["dates_outside_window"] += 1
            continue
        if len(set(s for s in subcases if s)) > 1:
            reasons["different_explicit_subcases"] += 1
            continue
        try:
            lat, lon = float(row["Latitude"]), float(row["Longitude"])
        except (ValueError, TypeError):
            reasons["missing_location"] += 1
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            reasons["missing_location"] += 1
            continue
        accepted.append((lat, lon, row["region"], geography[row["region"]], label(*values)))
    return accepted, dict(societies=len(sites), excluded=dict(reasons))


def label(husbandry, agriculture, settlement):
    if settlement <= 3:
        return 0 if husbandry >= 6 else 1
    if settlement >= 5 and agriculture >= 6:
        return 2
    return 3


def read_climate(folder):
    size = 1080, 2160
    cold, warm = np.full(size, np.inf), np.full(size, -np.inf)
    rain = np.zeros(size)
    land = np.ones(size, bool)
    for variable in ("tavg", "prec"):
        with ZipFile(folder / f"wc2.1_10m_{variable}.zip") as archive:
            for month in range(1, 13):
                with Image.open(BytesIO(archive.read(f"wc2.1_10m_{variable}_{month:02d}.tif"))) as raster:
                    nodata = float(raster.tag_v2[42113])
                    raw = np.asarray(raster)
                    tiepoint = raster.tag_v2[33922]
                    if (raw.shape != size or tuple(tiepoint) != (0., 0., 0., -180., 90., 0.)
                            or not np.allclose(raster.tag_v2[33550][:2], STEP)):
                        raise ValueError("WorldClim grid no longer matches the declared georeference")
                okay = np.isfinite(raw) & (raw != np.asarray(nodata, dtype=raw.dtype))
                land &= okay
                if variable == "tavg":
                    cold = np.minimum(cold, np.where(okay, raw, np.inf))
                    warm = np.maximum(warm, np.where(okay, raw, -np.inf))
                else:
                    rain += np.where(okay, raw, 0)
    if np.any((rain[land] < 0) | (cold[land] < -110) | (warm[land] > 65)):
        raise ValueError("Expected temperatures in Celsius and nonnegative precipitation in mm")
    return land, cold, warm, rain


def xyz(lat, lon):
    lat, lon = np.deg2rad(lat), np.deg2rad(lon)
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def pixel_xyz(mask):
    rows, cols = np.nonzero(mask)
    return rows, cols, xyz(90. - (rows + .5) * STEP, -180. + (cols + .5) * STEP)


def chord_to_km(chord):
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.clip(chord / 2, 0., 1.))


def physical(cold, warm, rain, water_km):
    return np.column_stack((cold, warm, np.log1p(rain), np.log1p(np.minimum(water_km, MAX_WATER_KM) / 25.))) / SCALES


def earth_features(data, observations_):
    land, cold, warm, rain = data
    lat_lon = np.array([r[:2] for r in observations_])
    rows, cols, land_xyz = pixel_xyz(land)
    distance, selection = cKDTree(land_xyz).query(xyz(*lat_lon.T))
    valid = chord_to_km(distance) <= 30.
    selection = selection[valid]
    r, c = rows[selection], cols[selection]
    _, _, water_xyz = pixel_xyz(~land)
    water, _ = cKDTree(water_xyz).query(land_xyz[selection])
    return physical(cold[r, c], warm[r, c], rain[r, c], chord_to_km(water)), valid


def prevalence(classes):
    counts = np.bincount(classes, minlength=len(CLASSES))
    return (counts + .5) / (counts.sum() + .5 * len(CLASSES))


def analogue_frequencies(train, classes, test):
    if len(train) < NEIGHBORS:
        raise ValueError("The reference set must contain all requested neighbors")
    tree = cKDTree(train)
    probabilities = np.empty((len(test), len(CLASSES)))
    distance = np.empty(len(test))
    count = min(len(train), NEIGHBORS + 1)
    tolerance = 1e-10
    for start in range(0, len(test), 4096):
        part = slice(start, start + 4096)
        gap, index = tree.query(test[part], k=count)
        closest = index[:, :NEIGHBORS]
        w = (gap[:, :NEIGHBORS] + .3) ** -2
        w *= NEIGHBORS / w.sum(1, keepdims=True)
        totals = np.stack([(w * (classes[closest] == k)).sum(1) for k in range(len(CLASSES))], axis=1)
        kth = gap[:, NEIGHBORS - 1]
        if count > NEIGHBORS:
            for i in np.flatnonzero(gap[:, NEIGHBORS] <= kth + tolerance):
                point = test[start + i]
                candidates = np.asarray(tree.query_ball_point(point, kth[i] + tolerance), int)
                distances = np.linalg.norm(train[candidates] - point, axis=1)
                boundary = distances >= kth[i] - tolerance
                weights = (distances + .3) ** -2
                # Split the marginal neighbor slots among equally distant observations.
                weights[boundary] *= (NEIGHBORS - np.count_nonzero(~boundary)) / np.count_nonzero(boundary)
                weights *= NEIGHBORS / weights.sum()
                totals[i] = np.bincount(classes[candidates], weights, minlength=len(CLASSES))
        probabilities[part] = (totals + .5) / (NEIGHBORS + .5 * len(CLASSES))
        distance[part] = kth
    return probabilities, distance


def score(y, p):
    selected = p[np.arange(len(y)), y]
    return dict(n=len(y), multiclass_logloss=float(-np.log(selected).mean()),
                classes={name: metrics(p[:, i], y == i) for i, name in enumerate(CLASSES)})


def transfer(x, y, macro, area, northern_areas):
    models = ("prevalence", "analogue")
    predictions = {model: np.full((len(y), len(CLASSES)), np.nan) for model in models}
    support = np.full(len(y), np.nan)
    folds = {}

    def fold(index):
        train = ~index
        prior = np.broadcast_to(prevalence(y[train]), (index.sum(), len(CLASSES)))
        candidate, distance = analogue_frequencies(x[train], y[train], x[index])
        return dict(zip(models, (prior, candidate))), distance

    for region in GEOGRAPHY:
        test = macro == region
        if not test.any():
            raise ValueError(f"No data for the declared holdout {region}")
        p, distance = fold(test)
        support[test] = distance
        for model in models:
            predictions[model][test] = p[model]
        folds[region] = {model: score(y[test], p[model]) for model in models}
    pooled = {model: score(y, p) for model, p in predictions.items()}
    equal = {}
    for model in models:
        equal[model] = dict(multiclass_logloss=float(np.mean([f[model]["multiclass_logloss"] for f in folds.values()])),
                            classes={name: float(np.mean([f[model]["classes"][name]["log_loss"] for f in folds.values()]))
                                     for name in CLASSES})
    n_mask = np.isin(area, northern_areas)
    p, _ = fold(n_mask)
    northern = {model: score(y[n_mask], p[model]) for model in models}
    qualified = []
    for name in CLASSES:
        if (pooled["analogue"]["classes"][name]["log_loss"] < pooled["prevalence"]["classes"][name]["log_loss"]
                and equal["analogue"]["classes"][name] < equal["prevalence"]["classes"][name]
                and northern["analogue"]["classes"][name]["log_loss"] < northern["prevalence"]["classes"][name]["log_loss"]):
            qualified.append(name)
    return dict(folds=folds, pooled=pooled, equal_region_weight=equal, northern_holdout=northern,
                qualified_classes=qualified, support_distance_p90=float(np.quantile(support, .9)))


def run(ethnography, climate, output):
    plan = json.loads(PLAN.read_text())
    if (tuple(plan["classes"]) != CLASSES or plan["neighbor_count"] != NEIGHBORS
            or not np.array_equal(plan["scales"], SCALES)):
        raise ValueError("The executable and declared comparison must agree")
    for folder, key in ((ethnography, "ethnographic_atlas"), (climate, "worldclim")):
        checked_directory(folder, plan["sources"][f"{key}_sha256"])
    obs, audit = observations(ethnography)
    features, valid = earth_features(read_climate(climate), obs)
    cohort = np.asarray(obs, object)[valid]
    area, macro, y = cohort[:, 2], cohort[:, 3], cohort[:, 4].astype(int)
    audit["excluded"]["no_climate_land_within_30km"] = int((~valid).sum())
    audit["retained"] = len(y)
    if len(y) + sum(audit["excluded"].values()) != audit["societies"]:
        raise ValueError("The sample accounting does not close")
    result = transfer(features, y, macro, area, plan["northern_eurasia"])
    output.mkdir(parents=True, exist_ok=True)
    reference = output / "private_reference.npz"
    np.savez_compressed(reference, features=features, classes=y)
    write_json(output / "earth_mobility_results.json", dict(
        source=plan["sources"], plan_sha256=file_hash(PLAN), producer_sha256=file_hash(Path(__file__)),
        reference_sha256=file_hash(reference), audit=audit, **result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ethnography", type=Path, required=True)
    parser.add_argument("--climate", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.ethnography, args.climate, args.out)
