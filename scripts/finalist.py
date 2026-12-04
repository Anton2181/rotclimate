"""Meta M3: declared finalist objective (policy v7).

    .venv/bin/python -I scripts/finalist.py REF_NAME CAND_DIR [CAND_DIR ...]

For each candidate directory (screen_v6 / PPE layout: candidate_<part> beside REF_NAME_<part> links, 8 dev6 parts) prints
    obj = S97 + 0.25 x mean of the five largest max(0, s_i - 1)
where s_i = 0.5 T_i / T_ref,i + 0.5 P_i / P_ref,i per region. The finalist is the candidate with the lowest obj (no
judgment calls): it rewards the pool score and charges concentrated harm (JJ failed on the boxes a low-S candidate
had over-wetted). Writes CAND_DIR/finalist.json.
"""
import json, sys
from pathlib import Path

import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
from gate_v3 import paired, score

PARTS = ["dev31", "retired_a", "retired_b", "retired_c", "tropical_t", "sealed_r", "sealed_S18", "sealed_U18", "retired_d"]
K, W = 5, 0.25


def error_scores(candidate, reference):
    """Return policy pool scores and per-region ratios from paired T and P errors."""
    candidate, reference = np.asarray(candidate, float), np.asarray(reference, float)
    if (reference.ndim != 2 or not len(reference) or reference.shape[-1] != 2
            or candidate.shape[-2:] != reference.shape):
        raise ValueError("Finalist errors must pair the same regions and two metrics")
    if (not np.isfinite(candidate).all() or not np.isfinite(reference).all()
            or np.any(candidate < 0.) or np.any(reference <= 0.)):
        raise ValueError("Finalist scores require finite errors and positive reference errors")
    pool = np.mean(candidate.mean(axis=-2) / reference.mean(axis=0), axis=-1)
    per_region = np.mean(candidate / reference, axis=-1)
    return pool, per_region


def harm_penalty(regional_scores):
    """Charge the largest five positive excesses, with unused slots worth zero."""
    values = np.asarray(regional_scores, float)
    worst = np.sort(values, axis=-1)[..., -K:]
    return W * np.maximum(worst - 1., 0.).sum(axis=-1) / K


def finalist_score(pool_score, regional_scores):
    return pool_score + harm_penalty(regional_scores)


def policy_errors(rows, names):
    return np.array([[rows[n]["temperature"]["monthly_mae_C"], rows[n]["rain"]["loss"]] for n in names])


def objective(d, ref):
    R, C = paired(d, ref, None, PARTS)
    s = score(R, C, list(R))["S"]
    _, regional = error_scores(policy_errors(C, R), policy_errors(R, R))
    worst = sorted(zip(R, regional.tolist()), key=lambda x: -x[1])[:K]
    pen = float(harm_penalty(regional))
    return dict(S=s, penalty=pen, obj=s + pen, worst=worst, n=len(R))


def main():
    ref, dirs = sys.argv[1], [Path(a) for a in sys.argv[2:]]
    rows = []
    for d in dirs:
        r = objective(d, ref); (d / "finalist.json").write_text(json.dumps(r, indent=1)); rows.append((r["obj"], d, r))
    for o, d, r in sorted(rows, key=lambda x: x[0]):
        print(f"{d.name:12s} obj {o:.4f}  S{r['n']} {r['S']:.4f}  penalty {r['penalty']:.4f}  worst " +
              " ".join(f"{n} {v:.3f}" for n, v in r["worst"][:3]))
    print("finalist:", sorted(rows, key=lambda x: x[0])[0][1].name)


if __name__ == "__main__":
    main()
