"""Propose parameter candidates under the exact finalist scoring formula.

    python -I scripts/finalist_emulate.py PLAN.json CANDIDATES.json

Fit a pool emulator and a regional emulator for each scored development region.
The ranked candidates are predictions for subsequent measured evaluation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import warnings

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from finalist import PARTS, error_scores, finalist_score, policy_errors
from gate_v3 import paired
from ppe import from_unit, to_unit


def load_measurements(plan):
    runs = ROOT / plan["out"] / "runs"
    names, signature = None, None
    samples, pool, regional = [], [], []
    for folder in sorted(runs.iterdir()):
        params = folder / "candidate_params.json"
        if folder.name == "w1_base" or not params.is_file():
            continue
        try:
            reference, candidate = paired(folder, plan["reference_name"], None, PARTS,
                                          require_forcing=plan.get("require_forcing_receipts", False))
        except FileNotFoundError:
            continue
        except ValueError as exc:
            if str(exc).startswith("incomplete run:"):
                continue
            raise
        present = sorted(reference)
        current = [(name, reference[name]["case_identity"], reference[name]["cells"], reference[name].get("forcing_inputs"))
                   for name in present]
        baseline = policy_errors(reference, present)
        if names is None:
            names, signature, baseline_errors = present, current, baseline
        if signature != current or not np.array_equal(baseline_errors, baseline):
            raise ValueError(f"{folder} has a different finalist reference")
        samples.append(to_unit(plan, json.loads(params.read_text())))
        score, regions = error_scores(policy_errors(candidate, present), baseline)
        pool.append(score)
        regional.append(regions)
    if len(samples) < 2:
        raise ValueError("At least two measured, paired candidates are required")
    x = np.asarray(samples)
    if not np.isfinite(x).all():
        raise ValueError("Finalist coordinates must be finite")
    return x, np.asarray(pool), np.asarray(regional), names


def fit_emulators(x, pool, regional):
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel

    def fit(y):
        kernel = ConstantKernel(1.) * RBF(np.full(x.shape[1], .5), (.05, 10.)) + WhiteKernel(1e-4, (1e-7, 1e-1))
        emulator = GaussianProcessRegressor(kernel, normalize_y=True, n_restarts_optimizer=1, random_state=1)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            return emulator.fit(x, y)

    return fit(pool), [fit(column) for column in regional.T]


def predict(emulators, coordinates):
    pool, regional = emulators
    return pool.predict(coordinates), np.column_stack([model.predict(coordinates) for model in regional])


def propose(plan):
    x, observed_pool, observed_regional, names = load_measurements(plan)
    emulators = fit_emulators(x, observed_pool, observed_regional)
    rng = np.random.default_rng(1)
    coordinates = rng.random((40000, x.shape[1]))
    for step in range(4):
        pool, regional = predict(emulators, coordinates)
        objective = finalist_score(pool, regional)
        best = np.argsort(objective, kind="stable")[:400]
        if step < 3:
            seeds = coordinates[best[:50]]
            nearby = np.clip(np.repeat(seeds, 200, axis=0)
                             + rng.normal(0, .05 / (step + 1), (50 * 200, x.shape[1])), 0., 1.)
            coordinates = np.vstack((coordinates[best], nearby))
    chosen = []
    for idx in best:
        if all(np.linalg.norm(coordinates[idx] - coordinates[old]) > .06 for old in chosen):
            chosen.append(idx)
        if len(chosen) == 8:
            break
    print(f"{len(x)} measured candidates, {len(names)} scored regions")
    output = []
    for idx in chosen:
        point = from_unit(plan, coordinates[idx])
        worst = sorted(zip(names, regional[idx]), key=lambda item: -item[1])[:3]
        print(round(objective[idx], 4), round(pool[idx], 4), {k: round(v, 2) for k, v in point.items()},
              [(name, round(score, 3)) for name, score in worst])
        output.append(point)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(propose(json.loads(args.plan.read_text())), indent=1) + "\n")


if __name__ == "__main__":
    main()
