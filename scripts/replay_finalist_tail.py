"""Replay observed and predicted finalist tails on two pinned Earth ensembles."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from finalist import error_scores, finalist_score
from finalist_emulate import ROOT, fit_emulators, predict
from local_benchmark_protocol import file_hash, write_json
from ppe import measurement_arrays

PLAN = ROOT / "calibration/finalist_tail_20261204/plan.json"
WAVES = ("W21", "W26")
THRESHOLD = 1.03


def replay(plan, records):
    names, x, candidate, reference = measurement_arrays(plan, records)
    if len(names) != 97:
        raise ValueError("The archived replay uses the 97-region cohort")
    pool, regional = error_scores(candidate, reference)
    measured = finalist_score(pool, regional)
    archived_mask = regional.max(axis=0) > THRESHOLD
    measured_pruned = finalist_score(pool, regional[:, archived_mask])
    shortfall = np.maximum(measured - measured_pruned, 0.)
    exact_order = np.argsort(measured, kind="stable")
    pruned_order = np.argsort(measured_pruned, kind="stable")
    exact_winner = int(exact_order[0])
    pruned_winner = int(pruned_order[0])

    test = np.arange(len(x)) % 4 == 3
    train = ~test
    test_names = [r["name"] for r, keep in zip(records, test) if keep]
    emulators = fit_emulators(x[train], pool[train], regional[train])
    predicted_pool, predicted_regions = predict(emulators, x[test])
    train_mask = regional[train].max(axis=0) > THRESHOLD
    actual = measured[test]
    rank = np.argsort(np.argsort(actual, kind="stable"), kind="stable") + 1
    predictions = {
        "thresholded": finalist_score(predicted_pool, predicted_regions[:, train_mask]),
        "all_regions": finalist_score(predicted_pool, predicted_regions),
    }
    scores = {}
    for model, result in predictions.items():
        best = int(np.argmin(result))
        error = result - actual
        scores[model] = dict(mae=float(np.abs(error).mean()), signed_error=float(error.mean()),
                             predicted_best=test_names[best], measured_rank=int(rank[best]),
                             measured_excess_over_best=float(actual[best] - actual.min()), estimates=result.tolist())

    return dict(reference=plan["reference_name"], regions=len(names), candidates=len(x),
                measured=dict(kept_regions=int(archived_mask.sum()),
                              changed_candidates=int(np.sum(shortfall > 1e-12)),
                              max_omitted_penalty=float(shortfall.max()), omissions=shortfall.tolist(),
                              top_five_overlap=int(len(set(exact_order[:5]) & set(pruned_order[:5]))),
                              exact_winner=records[exact_winner]["name"],
                              pruned_winner=records[pruned_winner]["name"],
                              exact_winner_score=float(measured[exact_winner]),
                              pruned_winner_true_score=float(measured[pruned_winner])),
                holdout=dict(training_candidates=int(train.sum()), test_candidates=int(test.sum()),
                             training_threshold_kept_regions=int(train_mask.sum()), candidate_ids=test_names,
                             measured_score=actual.tolist(), comparisons=scores))


def build(output):
    protocol = json.loads(PLAN.read_text())
    for name, digest in protocol["sources_sha256"].items():
        if file_hash(ROOT / name) != digest:
            raise ValueError(f"Unmatched archival input {name}")
    root = ROOT / "calibration/ppe_20261123"
    results = {}
    for wave in WAVES:
        plan = json.loads((root / f"plan_{wave}.json").read_text())
        rows = [json.loads(line) for line in (root / f"{wave}_records/results.jsonl").read_text().splitlines() if line.strip()]
        archived = [r for r in rows if r.get("ok") and r["name"] != "w1_base"]
        results[wave] = replay(plan, archived)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, dict(plan_sha256=file_hash(PLAN), source_sha256=protocol["sources_sha256"], waves=results))
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.out)
