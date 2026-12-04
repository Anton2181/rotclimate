"""Frozen refit declared in calibration/rain_shadow_20261115/refit_e75.json.  python3 -I scripts/refit_e75.py"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / 'scripts'))
from gate_v3 import EXCLUDED, paired, score
from local_benchmark_protocol import freeze
PLAN = json.loads((ROOT / 'calibration/rain_shadow_20261115/refit_e75.json').read_text())
OUT = ROOT / 'output/rain_shadow_20261115/refit_e75'; REF = ROOT / 'output/rain_shadow_20261115/gate_e75/ref'
PY = str(ROOT / '.venv/bin/python'); REF_NAME = 'r44'
PARTS = {'dev31': None, 'retired_a': 'calibration/sealed_20261031/regions.json', 'retired_b': 'calibration/sealed_20261031b/regions.json', 'retired_c': 'calibration/sealed_20261101c/regions.json'}


class NumericalCandidateFailure(RuntimeError):
    """The benchmark produced a failed numerical certificate for a candidate."""


def run_part(command, folder):
    folder.mkdir(parents=True, exist_ok=True)
    summary = folder / "summary.json"
    previous = summary.stat().st_mtime_ns if summary.is_file() else None
    log = folder / "benchmark.log"
    with log.open("ab") as stream:
        completed = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)
    if completed.returncode == 0:
        return
    if summary.is_file() and summary.stat().st_mtime_ns != previous:
        result = json.loads(summary.read_text())
        rows = result.get("regions", {})
        failures = result.get("failures", [])
        certified = [name for name in failures
                     if (rows.get(name, {}).get("numerics") or {}).get("all_checks_passed") is False]
        if result.get("complete") is False and failures and len(certified) == len(failures):
            raise NumericalCandidateFailure(f"Numerical checks failed in {', '.join(certified)}. See {log}")
    raise RuntimeError(f"Benchmark exited with status {completed.returncode}. See {log}")


def evaluate(name, params, *, workers=4):
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    f = d / "candidate_params.json"
    if not f.is_file() and any(d.glob("candidate_*/protocol.json")):
        raise ValueError(f"Existing benchmark parts have no saved candidate parameters: {d}")
    freeze(f, params)
    for part, spec in PARTS.items():
        o = d / f"candidate_{part}"
        lk = d / f"{REF_NAME}_{part}"
        if not lk.is_symlink():
            lk.symlink_to((REF / f"{REF_NAME}_{part}").resolve())
        summary = o / "summary.json"
        if summary.is_file() and json.loads(summary.read_text()).get("complete") is True:
            continue
        regs = ["dev31"] if spec is None else [r for r in json.loads((ROOT / spec).read_text()) if r not in EXCLUDED]
        cmd = [PY, "-I", str(ROOT / "scripts/benchmark_local.py"), "--fit", str(f), "--regions", *regs,
               "--workers", str(workers), "--out", str(o)]
        if spec:
            cmd += ["--region-specs", str(ROOT / spec)]
        run_part(cmd, o)
    R, C = paired(d, REF_NAME, None, list(PARTS))
    return score(R, C, list(R))


def main():
    best = json.loads((ROOT / PLAN['start']).read_text()); log = []; n = 0
    s = evaluate('e00_start', best); log.append(dict(name='e00_start', set={}, **s)); bestS = s['S']; print('start', round(bestS, 4), flush=True)
    for half in (False, True):
        for k, (kind, step) in PLAN['knobs'].items():
            st = (step ** 0.5 if kind == 'mul' else step / 2) if half else step
            for sign in (1, -1):
                if n >= 15: break
                v = best[k] * (st if sign > 0 else 1 / st) if kind == 'mul' else best[k] + sign * st
                trial = dict(best); trial[k] = v; n += 1; name = f'e{n:02d}_{k}_{v:.4g}'
                s = evaluate(name, trial); log.append(dict(name=name, set={k: v}, **s))
                print(name, round(s['S'], 4), 'T %+.3f P %+.3f' % (s['T'], s['P']), flush=True)
                if s['S'] < bestS: best, bestS = trial, s['S']; break
            (OUT / 'search.json').write_text(json.dumps(dict(log=log, best_S=bestS), indent=1) + '\n')
    (OUT / 'best_params.json').write_text(json.dumps(best, indent=1)); print('best', round(bestS, 4))


if __name__ == '__main__':
    main()
