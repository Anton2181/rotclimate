"""Audit road chronology and test held-out administrative tiers in Seshat."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from earth_hierarchy_settlement_scale import metrics, probabilities
from local_benchmark_protocol import file_hash, write_json
from polity.institution_evidence import value_evidence
from polity.institution_scope import group_scopes

PLAN = ROOT / "calibration/earth_roads_and_administrative_tiers_20261203/plan.json"
ROAD = "road"
ADMIN = "administrative_level"
SETTLEMENT = "settlement_hierarchy"
POPULATION = "population_of_the_largest_settlement"
FIELDS = (ROAD, ADMIN, SETTLEMENT, POPULATION)
DIRECT = {"A": 0, "P": 1}


def sheet_rows(sheet):
    rows = iter(sheet.values)
    headers = next(rows)
    for row in rows:
        if any(value is not None for value in row):
            yield dict(zip(headers, row))


def read_polities(path, fields=FIELDS):
    book = load_workbook(path, read_only=True, data_only=True)
    identity = lambda row: (row["polity_number"], row["polity_id"])
    try:
        polities = {}
        for row in sheet_rows(book["Polities"]):
            key = identity(row)
            if None in key or key in polities:
                raise ValueError(f"Polity identifier must be present and unique: {key}")
            polities[key] = row
        groups = defaultdict(lambda: defaultdict(list))
        for row in sheet_rows(book["Social complexity"]):
            field = row["variable_name"]
            if field not in fields:
                continue
            key = identity(row)
            if key not in polities or row["seshat_region"] != polities[key]["seshat_region"]:
                raise ValueError(f"Inconsistent polity provenance: {key}")
            groups[key][field].append(row)
    finally:
        book.close()
    return polities, groups


def flag_free(row):
    return not any(row[k] not in (False, None) for k in ("is_uncertain", "is_disputed"))


def numeric_bounds(row, minimum):
    lo, hi = row["value_from"], row["value_to"]
    value = value_evidence(lo, hi)
    if value["state"] in ("numeric_interval", "numeric_point") and lo >= minimum:
        return lo, hi


def threshold_label(bounds, threshold):
    if bounds is not None:
        lo, hi = bounds
        if lo >= threshold:
            return 1
        if hi < threshold:
            return 0


def road_state(row, codes):
    if row["value_to"] is None:
        return codes.get(row["value_from"])


def upward_windows(intervals):
    """Bracket rises only between nonoverlapping compatible source intervals."""
    spans = []
    for start, end, state in sorted(intervals):
        if spans and start <= spans[-1][1]:
            prior_start, prior_end, prior_state = spans[-1]
            if prior_state != state:
                return []
            spans[-1] = (prior_start, max(end, prior_end), state)
        else:
            spans.append((start, end, state))
    return [(prev_end, start) for (_, prev_end, prev), (start, _, current) in zip(spans, spans[1:])
            if prev == 0 and current == 1 and prev_end < start]


def dated_audit(polities, groups, thresholds):
    coverage = {name: Counter() for name in (ROAD, ADMIN)}
    jointly_exported = jointly_usable = 0
    ordering = {str(n): Counter() for n in thresholds}
    for key, polity in polities.items():
        dates, resolved = {}, {}
        for field in coverage:
            rows = groups[key][field]
            tally = coverage[field]
            tally["rows"] += len(rows)
            complete = sum(row["year_from"] is not None and row["year_to"] is not None for row in rows)
            tally["rows_with_both_bounds"] += complete
            tally["polities_with_both_bounds"] += bool(complete)
            dates[field] = bool(complete)
            scopes = group_scopes(rows, polity["start_year"], polity["end_year"], "explicit_only")
            resolved[field] = []
            for row, scope in zip(rows, scopes):
                if not scope["eligible"] or not flag_free(row):
                    continue
                value = road_state(row, DIRECT) if field == ROAD else numeric_bounds(row, 0)
                if value is not None:
                    resolved[field].append((scope["effective_from"], scope["effective_to"], value))
            tally["usable_explicit_rows"] += len(resolved[field])
            tally["polities_with_usable_explicit_rows"] += bool(resolved[field])
        jointly_exported += all(dates.values())
        jointly_usable += all(resolved.values())
        roads = upward_windows(resolved[ROAD])
        for threshold in thresholds:
            admins = []
            for start, end, bounds in resolved[ADMIN]:
                label = threshold_label(bounds, threshold)
                if label is not None:
                    admins.append((start, end, label))
            tiers = upward_windows(admins)
            counter = ordering[str(threshold)]
            counter["polities_with_road_adoption_window"] += bool(roads)
            counter["polities_with_tier_rise_window"] += bool(tiers)
            counter["polities_with_both_windows"] += bool(roads and tiers)
            for a0, a1 in roads:
                for b0, b1 in tiers:
                    name = "road_first" if a1 < b0 else "tiers_first" if b1 < a0 else "overlap"
                    counter[name] += 1
    return dict(polities=len(polities), variables={k: dict(v) for k, v in coverage.items()},
                polities_with_both_variables_dated=jointly_exported, polities_with_both_variables_usable=jointly_usable,
                admin_thresholds={k: dict(v) for k, v in ordering.items()})


def contemporary_cohort(polities, groups, regions, road_codes, threshold):
    cases = []
    audit = Counter()
    for key, polity in polities.items():
        entries = groups[key]
        if any(len(entries[field]) != 1 for field in FIELDS):
            audit["no_singleton_for_every_field"] += 1
            continue
        rows = {field: entries[field][0] for field in FIELDS}
        if not all(map(flag_free, rows.values())):
            audit["uncertain_or_disputed"] += 1
            continue
        scopes = [group_scopes([rows[field]], polity["start_year"], polity["end_year"], "documented_parent_scope")[0]
                  for field in FIELDS]
        if (not all(scope["eligible"] for scope in scopes)
                or max(scope["effective_from"] for scope in scopes) > min(scope["effective_to"] for scope in scopes)):
            audit["no_eligible_overlapping_scope"] += 1
            continue
        road = road_state(rows[ROAD], road_codes)
        if road is None:
            audit["road_code_outside_cohort"] += 1
            continue
        town_size = numeric_bounds(rows[POPULATION], 1)
        tier_count = numeric_bounds(rows[SETTLEMENT], 1)
        label = threshold_label(numeric_bounds(rows[ADMIN], 0), threshold)
        if town_size is None or tier_count is None or label is None:
            audit["missing_invalid_or_threshold_spanning_number"] += 1
            continue
        region = regions[polity["seshat_region"]]
        explicit_count = sum(scope["scope"] == "explicit_interval" for scope in scopes)
        cases.append((region, label, town_size, tier_count, road, explicit_count))
    if len(cases) + sum(audit.values()) != len(polities):
        raise ValueError("The complete-case account does not close")
    return cases, dict(audit)


def compare(cases, index):
    place, y, town_size, tiers, road, _ = map(np.asarray, zip(*cases))
    truth = y.astype(bool)
    x = np.column_stack((np.log(town_size[:, index]), tiers[:, index], road))
    predictions = {model: np.full(len(cases), np.nan) for model in ("settlements", "settlements_and_roads")}
    folds = {}
    for region in sorted(set(place)):
        test = place == region
        train = ~test
        folds[region] = {}
        for (model, scores), dimensions in zip(predictions.items(), (2, 3)):
            scores[test] = probabilities(x[train, :dimensions], truth[train], x[test, :dimensions])
            folds[region][model] = metrics(scores[test], truth[test])
    aggregate = {
        model: dict(pooled=metrics(p, truth), equal_region_weight={
            score: float(np.mean([fold[model][score] for fold in folds.values()]))
            for score in ("log_loss", "brier")}) for model, p in predictions.items()
    }
    return dict(aggregate=aggregate, folds=folds)


def run(workbook, plan):
    if file_hash(workbook) != plan["source"]["sha256"]:
        raise ValueError("Use the pinned Polaris release declared in the plan")
    polities, groups = read_polities(workbook)
    regions = {small: macro for macro, areas in plan["macroregions"].items() for small in areas}
    if set(regions) != {p["seshat_region"] for p in polities.values()}:
        raise ValueError("The macroregions must cover the exact workbook geography")
    dates = dated_audit(polities, groups, plan["targets"])
    results = {}
    for label, codes in plan["road_cohorts"].items():
        thresholds = {}
        for tier in plan["targets"]:
            cases, excluded = contemporary_cohort(polities, groups, regions, codes, tier)
            if len({case[0] for case in cases}) < 2:
                raise ValueError("Geographic transfer requires two or more populated macroregions")
            thresholds[str(tier)] = dict(
                included=len(cases), road_present=sum(case[4] for case in cases), tier_positive=sum(case[1] for case in cases),
                coverage_by_explicit_variables={str(k): v for k, v in sorted(Counter(case[5] for case in cases).items())},
                excluded=excluded, scores={bound: compare(cases, i) for i, bound in enumerate(plan["predictor_bounds"])})
        results[label] = thresholds
    return dict(source=plan["source"], chronology=dates, comparisons=results,
                plan_sha256=file_hash(PLAN), producer_sha256=file_hash(Path(__file__)),
                scope_adapter_sha256=file_hash(ROOT / "polity/institution_scope.py"),
                logistic_score_sha256=file_hash(ROOT / "scripts/earth_hierarchy_settlement_scale.py"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, run(args.workbook, json.loads(PLAN.read_text())))
