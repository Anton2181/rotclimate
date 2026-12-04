"""Check roads and public food storage against observed administrative depth."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from earth_roads_and_administrative_tiers import (
    ADMIN, FIELDS, PLAN as ROADS_PLAN, POPULATION, ROAD, ROOT, SETTLEMENT,
    file_hash, flag_free, group_scopes, metrics, numeric_bounds, probabilities,
    read_polities, road_state, threshold_label, write_json,
)

PLAN = ROOT / "calibration/year_round_center_support_20261204/plan.json"
FOOD = "food_storage_site"
VARIABLES = (*FIELDS, FOOD)
MODELS = ("settlements", "roads", "roads_and_stores")
METRICS = ("log_loss", "brier")


def cohort(polities, groups, regions, codes, threshold):
    cases = []
    skipped = Counter()
    for key, polity in polities.items():
        entries = groups[key]
        if any(len(entries[field]) != 1 for field in VARIABLES):
            skipped["no_singleton_for_every_field"] += 1
            continue
        rows = {field: entries[field][0] for field in VARIABLES}
        if not all(map(flag_free, rows.values())):
            skipped["uncertain_or_disputed"] += 1
            continue
        scopes = [group_scopes([row], polity["start_year"], polity["end_year"], "documented_parent_scope")[0]
                  for row in rows.values()]
        if (not all(scope["eligible"] for scope in scopes)
                or max(scope["effective_from"] for scope in scopes) > min(scope["effective_to"] for scope in scopes)):
            skipped["no_eligible_overlapping_scope"] += 1
            continue
        roads, stores = (road_state(rows[field], codes) for field in (ROAD, FOOD))
        if roads is None or stores is None:
            skipped["facility_state_outside_cohort"] += 1
            continue
        population = numeric_bounds(rows[POPULATION], 1)
        tiers = numeric_bounds(rows[SETTLEMENT], 1)
        label = threshold_label(numeric_bounds(rows[ADMIN], 0), threshold)
        if population is None or tiers is None or label is None:
            skipped["missing_invalid_or_threshold_spanning_number"] += 1
            continue
        explicit = sum(scope["scope"] == "explicit_interval" for scope in scopes)
        cases.append((regions[polity["seshat_region"]], label, population, tiers, roads, stores, explicit))
    if len(cases) + sum(skipped.values()) != len(polities):
        raise ValueError("The complete-case account does not close")
    return cases, dict(skipped)


def compare(cases, index):
    place, y, population, hierarchy, roads, stores, _ = map(np.asarray, zip(*cases))
    truth = y.astype(bool)
    features = np.column_stack((np.log(population[:, index]), hierarchy[:, index], roads, stores))
    predictions = {model: np.full(len(cases), np.nan) for model in MODELS}
    folds = {}
    for region in sorted(set(place)):
        test = place == region
        train = ~test
        folds[region] = {"cases": int(test.sum())}
        for dimensions, model in enumerate(MODELS, start=2):
            pred = probabilities(features[train, :dimensions], truth[train], features[test, :dimensions])
            predictions[model][test] = pred
            folds[region][model] = metrics(pred, truth[test])
    aggregate = {
        model: dict(pooled=metrics(values, truth), equal_region_weight={
            score: float(np.mean([fold[model][score] for fold in folds.values()])) for score in METRICS
        }) for model, values in predictions.items()
    }
    return dict(aggregate=aggregate, folds=folds)


def passes(primary, simpler, extended):
    for series in primary.values():
        for scores in (series["lower"], series["upper"]):
            if sum(f["cases"] >= 10 for f in scores["folds"].values()) < 5:
                return False
            baseline = scores["aggregate"][simpler]["equal_region_weight"]
            added = scores["aggregate"][extended]["equal_region_weight"]
            if any(added[key] >= baseline[key] for key in METRICS):
                return False
    return True


def run(workbook, out):
    earlier = json.loads(ROADS_PLAN.read_text())
    source_hash = file_hash(workbook)
    if source_hash != earlier["source"]["sha256"]:
        raise ValueError("Use the pinned Polaris release")
    polities, groups = read_polities(workbook, VARIABLES)
    regions = {area: tag for tag, areas in earlier["macroregions"].items() for area in areas}
    results = {}
    for threshold in earlier["targets"]:
        primary = {}
        for label, codes in earlier["road_cohorts"].items():
            cases, skipped = cohort(polities, groups, regions, codes, threshold)
            primary[label] = dict(cases=len(cases), positives=sum(case[1] for case in cases),
                                  explicit_scopes_all=sum(case[-1] == len(VARIABLES) for case in cases),
                                  exclusions=skipped, lower=compare(cases, 0), upper=compare(cases, 1))
        results[str(threshold)] = primary
    passed = {extra: passes(results["4"], base, extra) for base, extra in zip(MODELS, MODELS[1:])}
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, dict(protocol_sha256=file_hash(PLAN), producer_sha256=file_hash(Path(__file__)),
                         source_sha256=source_hash, polities=len(polities), facilities=[ROAD, FOOD],
                         passes_primary_transfer=passed, thresholds=results))
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.workbook, args.out)
