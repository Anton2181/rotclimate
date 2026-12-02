"""Compare training-only dispersion against the archived Earth footprint model."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.spatial.distance import cdist

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from geographic_extent_transfer import NAMES, fit
from polity.settlement_sizes import draws, generate_area
from run_roman_benchmark import masks, node_scores, score

PLAN = Path("calibration/roman_benchmark_20261117/footprint_dispersion.json")
GEOGRAPHIC = Path("output/geographic_extent_transfer_20261117")
ROMAN = Path("output/roman_benchmark_20261117")
PARENT = Path("output/urban_measurement_pilot_20261116/design.npz")
WINDOW = Path("output/settlement_locations_20261110/rome_inputs.npz")
PRIMARY = ("AD200_compatible", "AD200_strict")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def arrays(path):
    with np.load(path, allow_pickle=False) as archive:
        return dict(archive)


def load_inputs(evidence, plan):
    for path, expected in plan["fixed_inputs"].items():
        if digest(evidence / path) != expected:
            raise ValueError(f"Evidence identity changed: {path}")
    geo = read(evidence / GEOGRAPHIC / "qualification.json")
    roman = read(evidence / ROMAN / "qualification.json")
    preparation = read(evidence / ROMAN / "preparation.json")
    pins = plan["fixed_inputs"]
    for name in ("design.npz", "results.json", "ensembles.npz"):
        assert geo["files_sha256"][name] == pins[str(GEOGRAPHIC / name)]
    assert roman["files_sha256"]["predictions.csv"] == pins[str(ROMAN / "predictions.csv")]
    assert preparation["sources_sha256"][str(PARENT)] == pins[str(PARENT)]
    assert geo["sources_sha256"][str(WINDOW)] == pins[str(WINDOW)]
    original = arrays(evidence / PARENT)
    with (evidence / ROMAN / "predictions.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [int(row["source_row"]) for row in rows] == list(range(664))
    for row in rows:
        assert all(row[field] in {"True", "False"} for field in ("AD200_compatible", "strict_basis", "end_known"))
    np.testing.assert_array_equal(original["fold"], [int(row["outer"]) for row in rows])
    np.testing.assert_array_equal(original["strict"], [row["strict_basis"] == "True" for row in rows])
    np.testing.assert_array_equal(
        [preparation["province_names"][index] for index in original["province"]],
        [row["province"] for row in rows],
    )
    targets = dict(area=original["area"], strict=original["strict"],
                   year200=np.array([row["AD200_compatible"] == "True" for row in rows]),
                   end_known=np.array([row["end_known"] == "True" for row in rows]))
    assert targets["area"].shape == (664,) and np.all(np.isfinite(targets["area"]) & (targets["area"] > 0))
    assert {name: int(mask.sum()) for name, mask in masks(targets).items()} == preparation["targets"]
    design = arrays(evidence / GEOGRAPHIC / "design.npz")
    with np.load(evidence / WINDOW, allow_pickle=False) as window:
        rc = design["centre_rc"]
        row, col = rc.T
        latitude, longitude = window["lat"][row, col], window["lon"][row, col]
        np.testing.assert_array_equal(latitude, design["centre_lat"])
        np.testing.assert_array_equal(longitude, design["centre_lon"])
        distance = cdist(rc, rc) * float(window["cell_km"])
    group = 2 * (latitude >= 38).astype(int) + (longitude >= 17)
    np.testing.assert_array_equal(group, design["group"])
    for outer in range(4):
        test = group == outer
        train = ~test & np.all(distance[:, test] > 120, axis=1)
        np.testing.assert_array_equal(test, design[f"test_{outer}"])
        np.testing.assert_array_equal(train, design[f"train_{outer}"])
        for held in set(range(4)) - {outer}:
            inner_test = train & (group == held)
            inner_train = train & ~inner_test & np.all(distance[:, inner_test] > 120, axis=1)
            np.testing.assert_array_equal(inner_test, design[f"inner_test_{outer}_{held}"])
            np.testing.assert_array_equal(inner_train, design[f"inner_train_{outer}_{held}"])
    return (design, targets, read(evidence / GEOGRAPHIC / "results.json"),
            arrays(evidence / GEOGRAPHIC / "ensembles.npz"))


def choose_scale(matrix, log_area, design, outer, samples, bounds, multipliers):
    coefficients, sigma, inner = fit(matrix, log_area, design, outer)
    losses = []
    for multiplier in multipliers:
        regional = []
        for split in inner:
            test = design[f"inner_test_{outer}_{split['heldout']}"]
            mean = matrix[test] @ split["coefficients"]
            areas = generate_area(mean, sigma * multiplier, samples[:, test], *bounds)
            regional.append(float(node_scores(areas, np.exp(log_area[test]))["crps"].mean()))
        losses.append(float(np.mean(regional)))
    index = min(range(len(losses)), key=lambda i: (losses[i], abs(multipliers[i] - 1), multipliers[i]))
    return coefficients, sigma, multipliers[index], losses


def evaluate(areas, targets, groups):
    truth = targets["area"]
    logs = np.log(areas)
    lower, upper = np.quantile(logs, [0.1, 0.9], axis=0)
    covered = (np.log(truth) >= lower) & (np.log(truth) <= upper)
    scores = node_scores(areas, truth)
    for start in range(0, len(truth), 8):
        sl = slice(start, start + 8)
        sample = logs[:, sl]
        direct = np.abs(sample - np.log(truth[sl])).mean(0)
        direct -= 0.5 * np.abs(sample[:, None] - sample[None, :]).mean((0, 1))
        np.testing.assert_allclose(direct, scores["crps"][sl], rtol=0, atol=1e-12)
    for cohort, eligible in masks(targets).items():
        for region in ("pooled", *NAMES):
            use = eligible if region == "pooled" else eligible & (groups == NAMES.index(region))
            yield dict(
                cohort=cohort, region=region, **score(areas, truth, scores, use),
                coverage_80=float(covered[use].mean()) if use.any() else None,
                median_interval_width_factor=float(np.exp(np.median((upper-lower)[use]))) if use.any() else None,
            )


def development_gate(rows):
    by_key = {(r["cohort"], r["region"], r["method"]):r for r in rows if r["model"] == "H_reference"}
    checks = {}
    for cohort in PRIMARY:
        old, new = (by_key[cohort, "pooled", method] for method in ("rms", "crps"))
        checks[f"{cohort}_crps_gain_at_least_1pct"] = new["log_area_crps"] <= .99 * old["log_area_crps"]
        checks[f"{cohort}_coverage_error_not_increased"] = abs(new["coverage_80"]-.8) <= abs(old["coverage_80"]-.8)
        total = "mean_generated_total_area_ratio"
        checks[f"{cohort}_area_total_error_not_increased"] = abs(new[total]-1) <= abs(old[total]-1)
    for region in NAMES:
        old, new = (by_key["AD200_strict", region, method] for method in ("rms", "crps"))
        checks[f"{region}_strict_crps_loss_at_most_2pct"] = new["log_area_crps"] <= 1.02 * old["log_area_crps"]
    return checks


def render_evidence(path, window_path, scores):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    strict = {(row["model"], row["region"]): row for row in scores
              if row["cohort"] == "AD200_strict" and row["method"] == "crps"}
    figure, (map_ax, score_ax) = plt.subplots(1, 2, figsize=(12, 5), width_ratios=(1.15, 1))
    with np.load(window_path, allow_pickle=False) as window:
        map_ax.contourf(window["lon"], window["lat"], window["land"].astype(int),
                       levels=[0.5, 1.5], colors=["#e9ebdf"])
    map_ax.axhline(38, color="#687684", lw=1, ls="--")
    map_ax.axvline(17, color="#687684", lw=1, ls="--")
    for region, (lon, lat) in zip(NAMES, ((1, 32), (33, 32), (1, 49), (33, 49))):
        row = strict["H_reference", region]
        map_ax.text(lon, lat, f"{region} · {row['n']} records\n{row['coverage_80']:.1%} within range",
                    ha="center", va="center", fontsize=10, color="#163447",
                    bbox=dict(boxstyle="round,pad=.4", fc="white", ec="#bbcad1"))
    map_ax.set(xlim=(-17, 51), ylim=(23, 56), xlabel="Longitude (°E)", ylabel="Latitude (°N)",
               title="Observed coverage of the model’s 80% ranges", facecolor="#e8f0f3")

    regions = ("pooled", *NAMES)
    ratio = [strict["H_reference", name]["mean_generated_total_area_ratio"] for name in regions]
    positions = np.arange(len(regions))
    score_ax.axvline(1, color="#687684", lw=1, ls="--", label="Observed total")
    score_ax.barh(positions, ratio, color=["#224b5f" if v < 1 else "#813f32" for v in ratio], height=.55)
    for y, value in zip(positions, ratio):
        score_ax.text(value+.035, y, f"{value:.2f}×", va="center", fontsize=10)
    score_ax.set(yticks=positions, yticklabels=["All four", *NAMES], xlim=(0, 2.55),
                 xlabel="Mean generated area ÷ observed area", title="Generated area totals by held-out region")
    score_ax.invert_yaxis()
    score_ax.legend(loc="upper right", frameon=False, fontsize=9)
    score_ax.spines[["top", "right"]].set_visible(False)
    figure.suptitle("How well do city footprint ranges transfer across Roman regions?", fontsize=16)
    figure.text(.5, .04, "152 inhabited-area records at known sites. Occupation dates are compatible with AD 200. "
                "The footprint measurements have no phase dates.", ha="center", fontsize=9)
    figure.tight_layout(rect=(0.02, .08, .98, .93))
    figure.savefig(path, dpi=160)
    plt.close(figure)


def run(evidence, out):
    declaration = subprocess.check_output(["git", "show", f"HEAD:{PLAN}"], cwd=ROOT)
    assert declaration == (ROOT / PLAN).read_bytes(), "Commit the declaration before scoring"
    design, targets, previous, prior_draws = load_inputs(evidence, json.loads(declaration))
    plan = json.loads(declaration)
    np.testing.assert_array_equal(prior_draws["seeds"], np.arange(1000, 1256))
    samples = np.stack([draws(664, int(seed)) for seed in prior_draws["seeds"]])
    bounds = previous["bounds_ha"]
    y = np.log(targets["area"])
    selection, output, scores = [], {}, []
    ones = np.ones(664)
    for model in plan["models"]:
        matrix = ones[:, None] if model == "M0" else np.column_stack((ones, design["lnH"]))
        reference, candidate = np.zeros_like(samples), np.zeros_like(samples)
        for outer in range(4):
            test = design[f"test_{outer}"]
            scales = plan["scale_multipliers"]
            coefficients, rms, selected, losses = choose_scale(matrix, y, design, outer, samples, bounds, scales)
            changed = y.copy()
            changed[test] += 1000
            perturbed = choose_scale(matrix, changed, design, outer, samples, bounds, scales)
            np.testing.assert_array_equal(perturbed[0], coefficients)
            assert perturbed[1:] == (rms, selected, losses)
            mean = (matrix @ coefficients)[test]
            np.testing.assert_array_equal(mean, prior_draws[f"mean__{model}"][test])
            reference[:, test] = generate_area(mean, rms, samples[:, test], *bounds)
            candidate[:, test] = generate_area(mean, rms * selected, samples[:, test], *bounds)
            selection.append(dict(model=model, outer=NAMES[outer], rms=rms, multiplier=selected,
                                  tested_scales=scales, inner_equal_region_crps=losses))
        np.testing.assert_array_equal(reference, prior_draws[model])
        for method, values in (("rms", reference), ("crps", candidate)):
            output[f"{model}_{method}"] = values
            scores.extend(dict(model=model, method=method, **row)
                          for row in evaluate(values, targets, design["group"]))

    checks = development_gate(scores)
    out.mkdir(parents=True, exist_ok=False)
    with (out / "scores.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(scores[0]))
        writer.writeheader()
        writer.writerows(scores)
    np.savez_compressed(out / "ensembles.npz", **output)
    render_evidence(out / "footprint_evidence.png", evidence / WINDOW, scores)
    result = dict(status="exposed_Earth_footprint_development", plan_sha256=digest(ROOT / PLAN),
                  producer_sha256=digest(Path(__file__)), inputs_sha256=plan["fixed_inputs"],
                  files_sha256={name: digest(out / name) for name in ("scores.csv", "ensembles.npz", "footprint_evidence.png")},
                  replayed_reference_ensembles_exact=True, reconstructed_masks=32,
                  outer_outcome_perturbations=8, direct_crps_checks=4 * len(y),
                  selection=selection, development_checks=checks, passes_development_gate=all(checks.values()),
                  atlas_adopted=False, scores=scores)
    (out / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    for row in scores:
        if row["cohort"] in PRIMARY and row["region"] == "pooled":
            print(row)
    print("Development checks:", checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.evidence_root, args.out)
