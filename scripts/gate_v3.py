"""Policy v3 checks (calibration/local_accuracy_20261023/policy_v3.json) on paired benchmark runs.

    python -I scripts/gate_v3.py dev OUT REF_NAME      # REF/candidate _dev31 + _retired_{a,b,c} -> S49, T, P (and S31)
    python -I scripts/gate_v3.py dev4 OUT REF_NAME     # policy v4: the above + _tropical_t -> S55 gate, S49 guard
    python -I scripts/gate_v3.py dev5 OUT REF_NAME     # policy v5: dev4 parts + _sealed_r; 90 % bootstrap upper bound < 1
    python -I scripts/gate_v3.py dev6 OUT REF_NAME     # policy v6: 97 regions (+ sealed_S18, sealed_U18), 90 % upper < 1, regime guard 1.02
    python -I scripts/gate_v3.py sealed5 OUT REF_NAME [PART]  # policy v5: point S <= 1 and 90 % lower bound < 1 (default sealed_S18)
    python -I scripts/gate_v3.py fine OUT REF_NAME     # REF/candidate _fine28 -> S28
    python -I scripts/gate_v3.py sealed OUT REF_NAME [PART]   # REF/candidate _PART (default sealed_d) -> S
Writes OUT/v3_<stage>.json and exits 0 when the stage passes.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from local_benchmark_protocol import ForcingMismatch, verify_forcing


# policy v9 (29 Nov 2026, owner): land boxes south of 60 S are not scored (WorldClim's Antarctic field is off by up to
# 21 C against BAS READER stations); every scorer that loads through here drops them.
EXCLUDED = set(json.loads((Path(__file__).resolve().parents[1] / "calibration/local_accuracy_20261023/excluded_regions_v9.json").read_text())["regions"])


def load(folder, *, require_forcing=False):
    s = json.loads((folder / "summary.json").read_text())
    if s.get("complete") is not True:
        raise ValueError(f"incomplete run: {folder}")
    rows = {}
    for name, r in s["regions"].items():
        if name in EXCLUDED:
            continue
        if r.get("status") != "passed" or r.get("numerics", {}).get("all_checks_passed") is not True:
            raise ValueError(f"unverified result: {folder} {name}")
        receipt = r.get("forcing_inputs")
        if require_forcing and not receipt:
            raise ForcingMismatch(f"Missing forcing receipt: {folder} {name}")
        if receipt is not None and not isinstance(receipt, dict):
            raise ForcingMismatch(f"Invalid forcing receipt: {folder} {name}")
        rows[name] = r
    return rows


def paired(out, ref, _unused, parts, *, require_forcing=False):
    R, C = {}, {}
    for part in parts:
        r = load(out / f"{ref}_{part}", require_forcing=require_forcing)
        c = load(out / f"candidate_{part}", require_forcing=require_forcing)
        if set(r) != set(c):
            raise ValueError(f"different regions in {part}")
        for n in r:
            if r[n]["case_identity"] != c[n]["case_identity"] or r[n]["cells"] != c[n]["cells"]:
                raise ValueError(f"paired geography differs: {n}")
            verify_forcing(r[n].get("forcing_inputs"), c[n].get("forcing_inputs"), n, required=require_forcing)
        R.update(r); C.update(c)
    return R, C


def score(R, C, names):
    t = sum(C[n]["temperature"]["monthly_mae_C"] for n in names) / len(names)
    p = sum(C[n]["rain"]["loss"] for n in names) / len(names)
    tr = sum(R[n]["temperature"]["monthly_mae_C"] for n in names) / len(names)
    pr = sum(R[n]["rain"]["loss"] for n in names) / len(names)
    return dict(S=0.5 * t / tr + 0.5 * p / pr, T=t / tr - 1, P=p / pr - 1, n=len(names))


def main():
    stage, out, ref = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    if stage == "dev":
        R, C = paired(out, ref, None, ["dev31", "retired_a", "retired_b", "retired_c"])
        dev31 = list(load(out / f"{ref}_dev31"))
        s49, s31 = score(R, C, list(R)), score(R, C, dev31)
        groups = json.loads((ROOT / "calibration/local_accuracy_20261023/policy_v3.json").read_text())["groups"]
        rep = {g: score(R, C, m)["S"] for g, m in groups.items()}
        for part in ("retired_a", "retired_b", "retired_c"):
            rep[part] = score(R, C, list(load(out / f"{ref}_{part}")))["S"]
        passes = s49["S"] <= 0.995 and s49["T"] <= 0.01 and s49["P"] <= 0.01
        res = dict(stage="dev", S49=s49, S31=s31, groups_reported=rep, passes=bool(passes))
    elif stage == "dev4":
        parts = ["dev31", "retired_a", "retired_b", "retired_c", "tropical_t"]
        R, C = paired(out, ref, None, parts)
        t_names = list(load(out / f"{ref}_tropical_t"))
        s55 = score(R, C, list(R)); s49 = score(R, C, [n for n in R if n not in t_names]); st = score(R, C, t_names)
        passes = s55["S"] <= 0.995 and s55["T"] <= 0.01 and s55["P"] <= 0.01 and s49["S"] <= 1.0
        res = dict(stage="dev4", policy="policy_v4", S55=s55, S49=s49, S_t=st, passes=bool(passes))
    elif stage == "dev6":
        # policy v6 (calibration/local_accuracy_20261023/policy_v6.json): 97 regions, bootstrap, regime guard
        import numpy as np
        from score_ci import ci
        parts = ["dev31", "retired_a", "retired_b", "retired_c", "tropical_t", "sealed_r", "sealed_S18", "sealed_U18", "retired_d"]  # v8: + retired_d
        R, C = paired(out, ref, None, parts)
        names = sorted(R)
        a = np.array([[C[n]["temperature"]["monthly_mae_C"], R[n]["temperature"]["monthly_mae_C"],
                       C[n]["rain"]["loss"], R[n]["rain"]["loss"]] for n in names])
        b = ci(a); s_all = score(R, C, names)
        tags = json.loads((ROOT / "calibration/regimes_20261124/regimes_v2.json").read_text())["regimes"]
        reg = {}
        for g in sorted(set(tags.get(n, "untagged") for n in names)):
            reg[g] = score(R, C, [n for n in names if tags.get(n, "untagged") == g])["S"]
        passes = b["q95"] < 1.0 and s_all["T"] <= 0.01 and s_all["P"] <= 0.01 and max(reg.values()) <= 1.02
        res = dict(stage="dev6", policy="policy_v6", n=len(names), S=s_all, bootstrap=b, regimes=reg, passes=bool(passes))
    elif stage in ("dev5", "sealed5"):
        # policy v5 (calibration/local_accuracy_20261023/policy_v5.json): bootstrap over regions
        import numpy as np
        from score_ci import ci
        if stage == "dev5":
            parts = ["dev31", "retired_a", "retired_b", "retired_c", "tropical_t", "sealed_r"]
            R, C = paired(out, ref, None, parts)
            extra = set(load(out / f"{ref}_tropical_t")) | set(load(out / f"{ref}_sealed_r"))
            s49 = score(R, C, [n for n in R if n not in extra])
        else:
            R, C = paired(out, ref, None, [sys.argv[4] if len(sys.argv) > 4 else "sealed_S18"])
        names = sorted(R)
        a = np.array([[C[n]["temperature"]["monthly_mae_C"], R[n]["temperature"]["monthly_mae_C"],
                       C[n]["rain"]["loss"], R[n]["rain"]["loss"]] for n in names])
        b = ci(a); s_all = score(R, C, names)
        if stage == "dev5":
            passes = b["q95"] < 1.0 and s_all["T"] <= 0.01 and s_all["P"] <= 0.01 and s49["S"] <= 1.0
            res = dict(stage="dev5", policy="policy_v5", S=s_all, bootstrap=b, S49=s49, passes=bool(passes))
        else:
            passes = s_all["S"] <= 1.0 and b["q05"] < 1.0
            res = dict(stage="sealed5", policy="policy_v5", S=s_all, bootstrap=b, passes=bool(passes))
    elif stage == "fine":
        R, C = paired(out, ref, None, ["fine28"])
        s = score(R, C, list(R)); res = dict(stage="fine", S28=s, passes=bool(s["S"] <= 1.01))
    elif stage == "sealed":
        R, C = paired(out, ref, None, [sys.argv[4] if len(sys.argv) > 4 else "sealed_d"])   # e.g. sealed_f
        s = score(R, C, list(R))
        per = {n: dict(T=(C[n]["temperature"]["monthly_mae_C"], R[n]["temperature"]["monthly_mae_C"]),
                       P=(C[n]["rain"]["loss"], R[n]["rain"]["loss"])) for n in R}
        res = dict(stage="sealed", S=s, regions=per, passes=bool(s["S"] <= 1.0))
    else:
        raise SystemExit(__doc__)
    (out / f"v3_{stage}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "regions"}, indent=1))
    sys.exit(0 if res["passes"] else 1)


if __name__ == "__main__":
    main()
