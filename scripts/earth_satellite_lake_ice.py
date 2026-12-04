"""Transfer-test partial and complete lake ice frequencies from LI-CCR."""
from __future__ import annotations

import argparse
import csv
from io import StringIO
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from scipy.spatial import cKDTree

from earth_lake_ice_timing import ROOT, file_hash, load, monthly_climate, site_climate, verified, write_json

PLAN = ROOT / "calibration/satellite_lake_ice_20261204/plan.json"
ARCHIVE = "Lake_ice-cover_status_of_each_year.zip"
STATUS = "Lake_ice-cover_status_of_each_year_for_individual_lake.csv"
GPKG = "Lake_icecover_status_of_each_year_for_individual_lake.gpkg"
CLIMATE = "wc2.1_5m_tavg.zip"
SEASONS = tuple(str(i) for i in range(2002, 2024))
METHODS = {"air": 2, "air_and_area": 3}
K = 12
WARM = 23.0
QUERY = """
SELECT Hylak_id, ST_Area(ST_Transform(geom,6933))/1000000.0 AS area_km2,
       ST_X(ST_ClosestPoint(ST_Boundary(geom), ST_Centroid(geom))) AS lon,
       ST_Y(ST_ClosestPoint(ST_Boundary(geom), ST_Centroid(geom))) AS lat
FROM lake_icecover_status_of_each_year_for_individual_lake
"""


def lake_records(archive, hashes):
    with TemporaryDirectory(prefix="satellite-ice-") as temp, ZipFile(archive) as source:
        paths = {Path(p).name: p for p in source.namelist() if not p.endswith("/")}
        geometry = Path(temp) / GPKG
        with source.open(paths[GPKG]) as orig, geometry.open("wb") as target:
            shutil.copyfileobj(orig, target)
        verified(geometry, hashes[GPKG])
        states = Path(temp) / STATUS
        states.write_bytes(source.read(paths[STATUS]))
        with verified(states, hashes[STATUS]).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != ["Hydro_id", *SEASONS]:
                raise ValueError("Annual ice status has a different schema")
            status = {int(r["Hydro_id"]): [r[y] for y in SEASONS] for r in reader}
        table = subprocess.run(
            ["ogr2ogr", "-f", "CSV", "/vsistdout/", str(geometry), "-dialect", "SQLite", "-sql", QUERY],
            check=True, stdout=subprocess.PIPE, text=True,
        ).stdout
    records = sorted(csv.DictReader(StringIO(table)), key=lambda r: int(r["Hylak_id"]))
    ids = [int(r["Hylak_id"]) for r in records]
    if len(set(ids)) != len(ids) or set(ids) != set(status):
        raise ValueError("Satellite status and lake geometry must have the same unique HydroLAKES IDs")
    return records, status


def features(extremes, area):
    return np.column_stack((np.asarray(extremes) / 5., np.log10(area)))


def find_analogues(reference, status_frequency, query):
    tree = cKDTree(reference)
    cutoffs = np.asarray(tree.query(query, k=K)[0])[:, -1]
    probabilities = []
    for point, cutoff in zip(query, cutoffs):
        ties_tolerance = 1e-10
        indices = np.asarray(tree.query_ball_point(point, cutoff + ties_tolerance), int)
        distance = np.linalg.norm(reference[indices] - point, axis=1)
        inner = distance < cutoff - ties_tolerance
        outer = ~inner
        weights = np.where(inner, 1., (K - inner.sum()) / outer.sum())
        np.testing.assert_allclose(weights.sum(), K)
        probabilities.append(weights @ status_frequency[indices] / K)
    return np.asarray(probabilities), cutoffs


def brier(predicted, observed):
    """Mean multiclass Brier score over all years at each lake."""
    return np.square(predicted - observed).sum(1) + 1. - np.square(observed).sum(1)


def evaluate(catalog, frequency, west, warm):
    groups = {"All lakes": np.ones(len(west), bool), "Warm lakes": warm,
              "Western holdout": west, "Eastern holdout": ~west,
              "Warm west": warm & west, "Warm east": warm & ~west}
    pred = {label: np.zeros_like(frequency) for label in ("prevalence", *METHODS)}
    distances = {label: np.empty(len(west)) for label in METHODS}
    for test in (west, ~west):
        pred["prevalence"][test] = frequency[~test].mean(0)
        for label, dimensions in METHODS.items():
            pred[label][test], distances[label][test] = find_analogues(
                catalog[~test, :dimensions], frequency[~test], catalog[test, :dimensions],
            )
    results = {}
    for label, group in groups.items():
        results[label] = dict(lakes=int(group.sum()),
                              mean_frequency=frequency[group].mean(0).tolist() if group.any() else None,
                              brier={model: float(np.mean(brier(q[group], frequency[group]))) if group.any() else None
                                     for model, q in pred.items()})
    checked = ("All lakes", "Warm west", "Warm east")
    qualifying = [label for label in METHODS if all(
        results[g]["lakes"] >= 10 and results[g]["brier"][label] < results[g]["brier"]["prevalence"] for g in checked
    )]
    return results, distances, min(qualifying, key=lambda x: results["Warm lakes"]["brier"][x]) if qualifying else None


def build(archive, climate_source, output):
    paths = load(PLAN)["sources_sha256"]
    records, status = lake_records(verified(archive, paths[ARCHIVE]), paths)
    temperature = monthly_climate(verified(climate_source, paths[CLIMATE]), "tavg")
    exclusions = dict(outside_domain=0, incomplete_labels=0, no_climate=0)
    labels, ids, coordinates, areas, extrema = [], [], [], [], []
    for row in records:
        lake_id = int(row["Hylak_id"])
        area, lat, lon = (float(row[k]) if row[k] else np.nan for k in ("area_km2", "lat", "lon"))
        if not (100 <= area <= 100000 and 30 <= lat <= 90 and -180 <= lon <= 180):
            exclusions["outside_domain"] += 1
            continue
        series = status[lake_id]
        if any(state not in ("0", "1", "2") for state in series):
            exclusions["incomplete_labels"] += 1
            continue
        climate = site_climate(temperature, temperature, lat, lon)
        if climate is None:
            exclusions["no_climate"] += 1
            continue
        ids.append(lake_id)
        coordinates.append((lon, lat))
        extrema.append((float(climate[0].min()), float(climate[0].max())))
        areas.append(area)
        labels.append(np.bincount([int(s) for s in series], minlength=3) / len(SEASONS))
    extremes, area, frequency = np.asarray(extrema), np.asarray(areas), np.asarray(labels)
    coordinates = np.asarray(coordinates)
    catalog = features(extremes, area)
    west = coordinates[:, 0] < -30
    results, distances, selected = evaluate(catalog, frequency, west, extremes[:, 1] >= WARM)
    result = dict(scores=results, source_sha256=paths, exclusions=exclusions, source_lakes=len(records), seasons=SEASONS,
                  protocol_sha256=file_hash(PLAN), producer_sha256=file_hash(Path(__file__)),
                  coverage_cutoff={key: float(np.quantile(distances[key], .9)) for key in METHODS},
                  qualifying_model=selected, warm_threshold_c=WARM, neighbors=K)
    write_json(output, result)
    np.savez_compressed(output.with_suffix(".npz"), lake_id=ids, coordinates=coordinates, extremes=extremes,
                        area=area, observed_frequency=frequency, features=catalog)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--climate", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    build(args.archive, args.climate, args.out)
