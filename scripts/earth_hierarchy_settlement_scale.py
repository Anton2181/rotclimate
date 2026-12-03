"""Geographic transfer test for observed settlement scale and political tiers."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
PLAN = Path("calibration/earth_hierarchy_settlement_scale_20261203/plan.json")
FIELDS = ("EA004", "EA005", "EA030", "EA031", "EA033", "EA202")
GEOGRAPHY = {
    "Africa": ("West Tropical Africa", "West-Central Tropical Africa", "Northeast Tropical Africa",
               "East Tropical Africa", "South Tropical Africa", "Northern Africa", "Southern Africa",
               "Western Indian Ocean", "Macaronesia"),
    "Western Eurasia": ("Eastern Europe", "Western Asia", "Caucasus", "Southeastern Europe", "Southwestern Europe",
                        "Middle Europe", "Northern Europe", "Middle Asia", "Arabian Peninsula"),
    "Eastern Eurasia": ("Indian Subcontinent", "Malesia", "Indo-China", "China", "Eastern Asia",
                        "Siberia", "Russian Far East", "Mongolia"),
    "North America": ("Southwestern U.S.A.", "Northwestern U.S.A.", "Western Canada", "Mexico",
                      "Subarctic America", "South-Central U.S.A.", "North-Central U.S.A.", "Central America",
                      "Eastern Canada", "Southeastern U.S.A.", "Northeastern U.S.A.", "Caribbean"),
    "South America": ("Brazil", "Western South America", "Northern South America", "Southern South America",
                      "Subantarctic Islands"),
    "Oceania": ("Papuasia", "Southwestern Pacific", "Northwestern Pacific", "Australia", "South-Central Pacific",
                "New Zealand", "North-Central Pacific"),
}
TARGETS = {"beyond_local": 2, "three_or_more": 4}
MODELS = ("prevalence", "population", "settlement")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def clean_value(row):
    parameter = row["Var_ID"]
    if parameter == "EA202":
        try:
            population = float(row["Value"])
        except ValueError:
            return None
        return population if np.isfinite(population) and population > 0 else None
    _, _, code = row["Code_ID"].partition("-")
    maximum = {"EA004": 9, "EA005": 9, "EA030": 8, "EA031": 8, "EA033": 5}[parameter]
    minimum = 0 if parameter in ("EA004", "EA005") else 1
    if code.isdigit() and minimum <= int(code) <= maximum:
        return int(code)


def load_cohort(folder, plan):
    for name, checksum in plan["source"]["sha256"].items():
        if digest(folder / name) != checksum:
            raise ValueError(f"{name} differs from the declared D-PLACE revision")
    region_to_macro = {small: macro for macro, areas in GEOGRAPHY.items() for small in areas}
    with (folder / "societies.csv").open(newline="", encoding="utf-8") as file:
        societies = {row["ID"]: row["region"] for row in csv.DictReader(file)}
    if set(societies.values()) != region_to_macro.keys():
        raise ValueError("The region partition must cover exactly the source's areas")
    records = defaultdict(lambda: defaultdict(set))
    with (folder / "data.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            parameter = row["Var_ID"]
            if parameter not in FIELDS:
                continue
            value = clean_value(row)
            if value is not None:
                label = " ".join(row["sub_case"].casefold().split())
                records[row["Soc_ID"]][parameter].add((value, row["year"].strip(), label))
    used, quality = [], Counter()
    for key, region in societies.items():
        r = records[key]
        if any(len(r[p]) != 1 for p in FIELDS):
            quality["missing_or_ambiguous_value"] += 1
            continue
        values, dates, subcases = zip(*(next(iter(r[p])) for p in FIELDS))
        if any(not date.lstrip("-").isdigit() for date in dates):
            quality["missing_or_inexact_year"] += 1
            continue
        years = np.array(dates, dtype=int)
        hierarchy_year = int(years[4])
        if not 1500 <= hierarchy_year <= 1970 or np.any(np.abs(years - hierarchy_year) > 25):
            quality["dates_outside_window"] += 1
            continue
        if subcases[4] and subcases[5] and subcases[4] != subcases[5]:
            quality["different_explicit_subcases"] += 1
            continue
        husbandry, agriculture, mobility, local, hierarchy, population = values
        base = (np.log(population), agriculture, husbandry, mobility in (1, 2), mobility == 3, mobility == 4)
        extra = (min(local, 6), local >= 7, local == 8)
        used.append((region, region_to_macro[region], local, hierarchy, hierarchy_year, (*base, *extra)))
    if len(used) + sum(quality.values()) != len(societies):
        raise ValueError("The source-quality account does not close")
    return used, dict(societies=len(societies), retained=len(used), excluded=dict(quality))


def probabilities(x, labels, target):
    """Unpenalized intercept and unit ridge on standardized slopes."""
    prevalence = (labels.sum() + .5) / (len(labels) + 1.)
    if np.unique(labels).size < 2:
        return np.full(len(target), prevalence)
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1
    design = np.column_stack((np.ones(len(x)), (x - mean) / scale))
    heldout = np.column_stack((np.ones(len(target)), (target - mean) / scale))

    def objective(beta):
        signed = design @ beta
        penalty = .5 * (beta[1:] @ beta[1:])
        grad = design.T @ (expit(signed) - labels)
        grad[1:] += beta[1:]
        return np.sum(np.logaddexp(0, signed) - labels * signed) + penalty, grad

    initial = np.zeros(design.shape[1])
    initial[0] = np.log(prevalence / (1 - prevalence))
    fit = minimize(objective, initial, jac=True, method="BFGS")
    if not fit.success and np.max(np.abs(fit.jac)) > 1e-5:
        raise ValueError(f"Ridge fit did not converge: {fit.message}")
    return expit(heldout @ fit.x)


def metrics(prediction, truth):
    p = np.clip(prediction, 1e-12, 1 - 1e-12)
    positive = int(truth.sum())
    negative = len(truth) - positive
    ranks = rankdata(p)
    return dict(n=len(truth), positives=positive,
                log_loss=float(-np.mean(truth * np.log(p) + ~truth * np.log1p(-p))),
                brier=float(np.mean((p - truth) ** 2)),
                auc=float((ranks[truth].sum() - positive * (positive + 1) / 2) / (positive * negative))
                if positive and negative else None)


def score_fold(features, truth, held):
    test, train = truth[held], truth[~held]
    predictions = {
        "prevalence": np.full(held.sum(), (train.sum() + .5) / (len(train) + 1.)),
        **{model: probabilities(features[~held, :cols], train, features[held, :cols])
           for model, cols in (("population", 6), ("settlement", 9))},
    }
    return predictions, {model: metrics(p, test) for model, p in predictions.items()}


def compare(rows, north_areas):
    area, macro, sizes, hierarchy, years, features = (np.asarray(column) for column in zip(*rows))
    north = np.isin(area, north_areas)
    result = dict(n=len(rows), first_year=int(years.min()), last_year=int(years.max()),
                  size_distribution={str(k): int((sizes == k).sum()) for k in range(1, 9)},
                  area_count=len(set(area)), targets={})
    for label, threshold in TARGETS.items():
        truth = hierarchy >= threshold
        predictions = {model: np.full(len(rows), np.nan) for model in MODELS}
        folds = {}
        for place in GEOGRAPHY:
            held = macro == place
            if not held.any():
                continue
            p, folds[place] = score_fold(features, truth, held)
            for model, values in p.items():
                predictions[model][held] = values
        if not all(np.isfinite(p).all() for p in predictions.values()):
            raise ValueError("Each observation requires a geographic holdout prediction")
        result["targets"][label] = dict(
            folds=folds,
            pooled={m: metrics(p, truth) for m, p in predictions.items()},
            equal_region_log_loss={m: float(np.mean([f[m]["log_loss"] for f in folds.values()])) for m in MODELS},
            north_holdout=score_fold(features, truth, north)[1] if north.any() else {"n": 0})
    return result


def main(folder, output):
    plan_path = ROOT / PLAN
    if subprocess.check_output(["git", "show", f"HEAD:{PLAN.as_posix()}"], cwd=ROOT) != plan_path.read_bytes():
        raise ValueError("The declared plan must match its committed version")
    plan = json.loads(plan_path.read_text())
    rows, quality = load_cohort(folder, plan)
    result = dict(plan_sha256=digest(plan_path), source=plan["source"], quality=quality,
                  primary=compare(rows, plan["north"]),
                  no_large_urban_codes=compare([r for r in rows if r[2] <= 6], plan["north"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    main(args.folder, args.out)
