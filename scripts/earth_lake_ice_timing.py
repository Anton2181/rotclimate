"""Transfer-test a recurring lake ice calendar on observed Earth lake seasons."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
from pathlib import Path

import numpy as np

from earth_fish_shoreline_sensitivity import monthly_climate, site_climate
from stage_generated_river_reach import load
from local_benchmark_protocol import file_hash, write_json
from stage_seasonal_town_cereal import verified

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "calibration/lake_ice_timing_20261204/plan.json"
REGIONS = {"N": "North America", "E": "Europe", "A": "Asia"}
MONTH_EDGES = np.r_[0, np.cumsum([31, 30, 31, 30, 31, 31, 28, 31, 30, 31, 30, 31])]
CENTERS = (MONTH_EDGES[:-1] + MONTH_EDGES[1:]) / 2
DAY_ENDS = np.arange(1, 366)
DAY_CENTERS = DAY_ENDS - .5
MODES = ("monthly_air", "daily_air", "degree_days")


def event_date(record, event):
    return date(*(int(record[f"{event}_{part}"]) for part in ("year", "month", "day")))


def observations(ice, properties):
    with properties.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
        physical = {r["lakecode"]: r for r in csv.DictReader(stream) if r["lakeorriver"] == "L"}
    by_winter = defaultdict(lambda: defaultdict(set))
    exclusions = Counter()
    with ice.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
        for r in csv.DictReader(stream):
            year = r["season"][:4]
            if r["lakeorriver"] != "L" or not year.isdigit() or not 1970 <= int(year) < 2000:
                continue
            if r["froze"] != "Y":
                exclusions["no_freeze_or_other_status"] += 1
                continue
            start, end = date(int(year), 8, 1), date(int(year) + 1, 8, 1)
            try:
                on, off = event_date(r, "iceon"), event_date(r, "iceoff")
            except ValueError:
                exclusions["missing_or_invalid_dates"] += 1
                continue
            if not start <= on < off < end:
                exclusions["outside_ice_year"] += 1
                continue
            scale = 365. / (end - start).days
            by_winter[r["lakecode"]][year].add(((on - start).days * scale, (off - start).days * scale))
    accepted = []
    for code, winters in sorted(by_winter.items()):
        dates = [next(iter(pair)) for pair in winters.values() if len(pair) == 1]
        exclusions["ambiguous_site_winters"] += sum(len(pair) != 1 for pair in winters.values())
        if len(dates) < 10:
            exclusions["sites_below_ten_clear_winters"] += 1
            continue
        meta = physical.get(code, {})
        try:
            lat, lon = (float(meta[k]) for k in ("lat_decimal", "lon_decimal"))
        except (ValueError, KeyError):
            exclusions["sites_without_coordinates"] += 1
            continue
        if not (30. <= lat <= 90 and -180 <= lon <= 180 and meta["continent"] in REGIONS):
            exclusions["site_outside_geography"] += 1
            continue
        accepted.append((code, lat, lon, meta["continent"], len(dates), np.median(dates, axis=0)))
    return accepted, exclusions


def daily_climate(monthly):
    values = np.asarray(monthly, float)
    if values.ndim != 2 or values.shape[0] != 12 or not np.isfinite(values).all():
        raise ValueError("Provide 12 finite monthly air temperatures for every site")
    augmented = np.r_[CENTERS[-1] - 365., CENTERS, CENTERS[0] + 365.]
    shifted = values[np.r_[6, np.arange(7, 12), np.arange(7), 7]]
    left = np.searchsorted(augmented, DAY_CENTERS) - 1
    portion = (DAY_CENTERS - augmented[left]) / (augmented[left + 1] - augmented[left])
    return (1. - portion[:, None]) * shifted[left] + portion[:, None] * shifted[left + 1]


def temp_sums(daily):
    freeze = np.cumsum(np.maximum(-daily, 0), axis=0)
    after_low = DAY_CENTERS[:, None] > DAY_CENTERS[np.argmin(daily, axis=0)]
    thaw = np.cumsum(np.where(after_low, np.maximum(daily, 0), 0), axis=0)
    return freeze, thaw


def start_at(condition, dates):
    return np.where(condition.any(0), dates[condition.argmax(0)], np.nan)


def window(start, end):
    return np.where((end > start)[None], np.stack((start, end)), np.nan).T


def air_reference(monthly, daily):
    ordered = np.roll(monthly, -7, axis=0)
    cold = ordered <= 0
    start = start_at(cold, MONTH_EDGES[:-1])
    end = start_at(cold[::-1], MONTH_EDGES[1:][::-1])
    monthly_dates = window(start, np.where(end < 365, end, np.nan))
    start = start_at(daily <= 0, DAY_CENTERS)
    after_low = DAY_CENTERS[:, None] > DAY_CENTERS[np.argmin(daily, axis=0)]
    end = start_at((daily > 0) & after_low, DAY_CENTERS)
    return monthly_dates, window(start, end)


def fit_thresholds(sums, observed):
    query = np.r_[0., DAY_ENDS]
    return [max(1., float(np.median([np.interp(day, query, np.r_[0., values])
                                       for day, values in zip(observed[:, i], cumulative.T)])))
            for i, cumulative in enumerate(sums)]


def degree_days(sums, thresholds):
    start, end = (start_at(s >= limit, DAY_ENDS) for s, limit in zip(sums, thresholds))
    return window(start, end)


def summarize(region, actual, model):
    within = {name: region == code for code, name in REGIONS.items()} | {"Pooled": np.ones(len(region), bool)}
    common = np.logical_and.reduce([np.isfinite(guess).all(1) for guess in model.values()])
    stats = {}
    for group, mask in within.items():
        paired = mask & common
        values = actual[paired]
        result = {}
        for name, guess in model.items():
            residual = guess[paired] - values
            mean = np.abs(residual).mean(0)
            result[name] = dict(predicted_sites=int(np.sum(mask & np.isfinite(guess).all(1))),
                                ice_on_mae_days=float(mean[0]), ice_off_mae_days=float(mean[1]),
                                mean_endpoint_mae_days=float(mean.mean()),
                                duration_mae_days=float(np.abs(np.diff(residual, axis=1)).mean()))
        stats[group] = dict(sites=int(mask.sum()), common_sites=int(paired.sum()), scores=result)
    return stats


def build(ice_folder, climate_folder, output):
    plan = load(PLAN)
    names = plan["sources_sha256"]
    climate_name = "wc2.1_5m_tavg.zip"
    records, checks = observations(*(verified(ice_folder / name, names[name]) for name in
                                     ("liag_freeze_thaw_table.csv", "liag_physical_character_table.csv")))
    temperature = monthly_climate(verified(climate_folder / climate_name, names[climate_name]), "tavg")
    rows, climates = [], []
    for code, lat, lon, region, n, dates in records:
        sample = site_climate(temperature, temperature, lat, lon)
        if sample is None:
            checks["sites_without_worldclim_land"] += 1
            continue
        rows.append((code, region, n, dates))
        climates.append(sample[0])
    coords = np.array(climates, float).T
    observed = np.stack([r[3] for r in rows])
    region = np.array([r[1] for r in rows])
    daily = daily_climate(coords)
    sums = temp_sums(daily)
    monthly, interpolated = air_reference(coords, daily)
    predictions = np.full(observed.shape, np.nan)
    chosen = {}
    for code, name in REGIONS.items():
        test = region == code
        chosen[name] = fit_thresholds([s[:, ~test] for s in sums], observed[~test])
        predictions[test] = degree_days([s[:, test] for s in sums], chosen[name])
    model = dict(zip(MODES, (monthly, interpolated, predictions)))
    stats = summarize(region, observed, model)
    pooled = stats["Pooled"]
    comparison = lambda block: block["scores"]["degree_days"]["mean_endpoint_mae_days"] - block["scores"]["monthly_air"]["mean_endpoint_mae_days"]
    gate = (pooled["scores"]["degree_days"]["predicted_sites"] / pooled["sites"] >= .9
            and comparison(pooled) < 0 and all(comparison(stats[r]) <= 5 for r in REGIONS.values()))
    record = dict(scores=stats, observation_exclusions=dict(checks), usable_paired_winters=int(sum(r[2] for r in rows)),
                  holdout_thresholds_degree_days=chosen, final_thresholds_degree_days=fit_thresholds(sums, observed),
                  atlas_gate_passed=gate, source_sha256=names, protocol_sha256=file_hash(PLAN),
                  producer_sha256=file_hash(Path(__file__)))
    write_json(output, record)
    # Keep climate and date vectors beside the output for independent replay.
    np.savez_compressed(output.with_suffix(".npz"), region=region, observed=observed, monthly_climate=coords, **model)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ice", type=Path, required=True)
    parser.add_argument("--climate", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    build(args.ice, args.climate, args.out)
