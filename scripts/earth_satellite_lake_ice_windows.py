"""Validate the transfer of first-to-last satellite ice spans across Earth."""
from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

import numpy as np

from earth_satellite_lake_ice import K, ROOT, SEASONS, WARM, file_hash, find_analogues, load, verified, write_json

PLAN = ROOT / "calibration/satellite_lake_ice_windows_20261204/plan.json"
METRICS = {"any_ice": "First-to-last ice span", "complete_ice": "Complete ice span"}
DATE_FIELDS = ("FUS", "FUE", "BUS", "BUE", "ICD", "CICD")
MIN_YEARS = 18
MONTHS = ("Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul")
GROUPS = ("All lakes", "Warm lakes", "Warm west", "Warm east")


def month_bounds(year):
    start = date(year, 1, 1)
    return np.array([(date(y, m, 1) - start).days + 1
                     for y, m in [(year, m) for m in range(8, 13)] + [(year + 1, m) for m in range(1, 9)]])


def season_spans(state, record, bounds):
    if state == 0:
        if np.isfinite(record).any():
            raise ValueError("An ice-free winter has ice phenology")
        return np.zeros((2, 12))
    if state not in (1, 2):
        raise ValueError("Invalid ice status")
    start, complete_start, complete_end, end, duration, complete_duration = record
    if state == 1 and np.isfinite([complete_start, complete_end, complete_duration]).any():
        raise ValueError("A partial winter has complete ice phenology")
    required = record if state == 2 else [start, end, duration]
    if not np.isfinite(required).all():
        return None
    if not bounds[0] <= start <= end < bounds[-1] or duration != end - start + 1:
        raise ValueError("First-to-last ice endpoints and duration disagree")
    if state == 2 and (not start <= complete_start <= complete_end <= end
                       or complete_duration != complete_end - complete_start + 1):
        raise ValueError("Complete ice endpoints and duration disagree")
    left = np.array([start, complete_start if state == 2 else start])
    right = np.array([end + 1, complete_end + 1 if state == 2 else start])
    return np.maximum(0, np.minimum(right[:, None], bounds[1:]) - np.maximum(left[:, None], bounds[:-1]))


def data_rows(path, id_column, fields, cohort):
    records = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != [id_column, *fields]:
            raise ValueError(f"{path.name} has a different schema")
        for record in reader:
            lake = int(record[id_column])
            if lake in cohort:
                if lake in records:
                    raise ValueError(f"Duplicate phenology or status for lake {lake}")
                records[lake] = [record[k] for k in fields]
    if records.keys() != cohort:
        raise ValueError(f"{path.name} does not cover the Earth cohort")
    return records


def observations(ids, status_source, phenology_source):
    cohort = set(ids)
    states = data_rows(status_source, "Hydro_id", SEASONS, cohort)
    fields = [f"{k}_{year}" for year in SEASONS for k in DATE_FIELDS]
    phenology = data_rows(phenology_source, "Hylak_id", fields, cohort)
    bounds = [month_bounds(int(year)) for year in SEASONS]
    counts = dict(ice_free=0, partial=0, complete=0, missing_dates=0)
    kept, averages, years = [], [], []
    for lake in ids:
        records = np.array([float(v) if v else np.nan for v in phenology[lake]]).reshape(len(SEASONS), -1)
        usable = []
        for state, dates, months in zip(states[lake], records, bounds):
            spans = season_spans(int(state), dates, months)
            if spans is None:
                counts["missing_dates"] += 1
                continue
            usable.append(spans)
            counts[("ice_free", "partial", "complete")[int(state)]] += 1
        kept.append(len(usable) >= MIN_YEARS)
        if kept[-1]:
            averages.append(np.mean(usable, axis=0))
            years.append(len(usable))
    return np.array(kept), np.array(averages), np.array(years), counts


def evaluate(features, monthly, west, warm):
    predicted, baselines = np.empty_like(monthly), np.empty_like(monthly)
    distance = np.empty(len(features))
    for holdout in (west, ~west):
        added, distance[holdout] = find_analogues(
            features[~holdout], monthly[~holdout].reshape(-1, 24), features[holdout],
        )
        predicted[holdout] = added.reshape(-1, 2, 12)
        baselines[holdout] = monthly[~holdout].mean(0)
    masks = (np.ones(len(west), bool), warm, warm & west, warm & ~west)
    scores = {}
    for group, mask in zip(GROUPS, masks):
        scores[group] = dict(lakes=int(mask.sum()))
        for key, given in (("annual", lambda x: x.sum(axis=2)), ("monthly", lambda x: x)):
            actual = given(monthly[mask])
            scores[group][key] = {
                name: dict(zip(METRICS, np.abs(given(values[mask]) - actual).reshape(mask.sum(), 2, -1).mean((0, 2))))
                for name, values in (("training_mean", baselines), ("analogues", predicted))
            }
    gate = {}
    for period in ("annual", "monthly"):
        gate[period] = [metric for metric in METRICS if all(
            scores[group]["lakes"] >= 10 and scores[group][period]["analogues"][metric] < scores[group][period]["training_mean"][metric]
            for group in ("All lakes", "Warm west", "Warm east")
        )]
    return scores, gate, float(np.quantile(distance, .9))


def build(reference, status, phenology, output):
    hashes = load(PLAN)["sources_sha256"]
    with np.load(verified(reference, hashes["earth_satellite_lake_ice.npz"]), allow_pickle=False) as source:
        lake_id, coordinates, extremes, features = (source[k] for k in ("lake_id", "coordinates", "extremes", "features"))
    retained, monthly, years, counts = observations(
        lake_id, verified(status, hashes["latest-status.csv"]), verified(phenology, hashes["Lake_ice_phenology.csv"]),
    )
    west = coordinates[retained, 0] < -30
    warm = extremes[retained, 1] >= WARM
    scores, gate, cutoff = evaluate(features[retained], monthly, west, warm)
    output.parent.mkdir(parents=True, exist_ok=True)
    reference_out = output.with_suffix(".npz")
    np.savez_compressed(reference_out, features=features[retained], monthly=monthly, usable_seasons=years,
                        lake_id=lake_id[retained], west=west, warm=warm)
    write_json(output, dict(protocol_sha256=file_hash(PLAN), producer_sha256=file_hash(Path(__file__)),
                           sources_sha256=hashes, source_lakes=len(lake_id), usable_lakes=int(retained.sum()),
                           seasons=SEASONS, season_counts=counts, warm_threshold_c=WARM, neighbors=K,
                           scores=scores, passed=gate, coverage_cutoff=cutoff, reference_sha256=file_hash(reference_out)))
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--status", type=Path, required=True)
    parser.add_argument("--phenology", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.reference, args.status, args.phenology, args.out)
