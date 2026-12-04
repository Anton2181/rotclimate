"""Verify the neutral W45 control against the portable r71 reference."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from finalist import error_scores, finalist_score, policy_errors
from gate_v3 import paired
from local_benchmark_protocol import file_hash, write_json
from ppe import base_params, read_design, read_results
from refit_e75 import PARTS

PLAN = ROOT / "calibration/forcing_receipts_20261204/W45_rebuilt_reference.json"
CONTROL_PLAN = ROOT / "calibration/w45_neutral_control_20261204/plan.json"


def audit(plan_path):
    plan = json.loads(plan_path.read_text())
    output = ROOT / plan["out"]
    design = read_design(output)
    first = design[0]
    if first["name"] != "w1_base" or first["x"]["subpolar_heat"] != 0. or len(design) != 41:
        raise ValueError("The audit requires the declared 41-point W45 design and disabled heat control")
    record = next(row for row in read_results(output) if row["name"] == first["name"])
    folder = output / "runs" / first["name"]
    params = folder / "candidate_params.json"
    if (not record["ok"] or record["x"] != first["x"]
            or json.loads(params.read_text()) != (base_params(plan) | first["x"])):
        raise ValueError("The control ledger does not match the defined first point")
    ref, control = paired(folder, plan["reference_name"], None, PARTS.keys() | plan["extra_parts"].keys(), require_forcing=True)
    if len(ref) != 142 or record["regions"].keys() != ref.keys():
        raise ValueError("The control and receipt must cover the entire 142-region reference")
    names = sorted(ref)
    expected, actual = policy_errors(ref, names), policy_errors(control, names)
    np.testing.assert_array_equal(np.column_stack((actual, expected)), [record["regions"][name] for name in names])
    pool, regional = error_scores(actual, expected)
    max_loss_difference = np.abs(actual - expected).max(axis=0)
    files_equal = sum(ref[n]["cells_sha256"] == control[n]["cells_sha256"] for n in names)
    return dict(control_protocol_sha256=file_hash(CONTROL_PLAN), campaign_plan_sha256=file_hash(plan_path),
                params_sha256=file_hash(params), design_sha256=file_hash(output / "design.json"),
                regions=len(names), exact_temperature_mae_regions=int(np.sum(actual[:, 0] == expected[:, 0])),
                exact_rain_loss_regions=int(np.sum(actual[:, 1] == expected[:, 1])),
                max_temperature_mae_difference_c=float(max_loss_difference[0]),
                max_rain_loss_difference=float(max_loss_difference[1]), identical_cell_packets=files_equal,
                pooled_score=float(pool), finalist_score=float(finalist_score(pool, regional)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence = audit(args.plan)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, evidence)
    print(json.dumps(evidence, indent=2))
    if evidence["identical_cell_packets"] != evidence["regions"]:
        raise SystemExit("The neutral control did not reproduce every reference cell packet")


if __name__ == "__main__":
    main()
