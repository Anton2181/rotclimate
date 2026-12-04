"""Side project: world refit with two targets only (calibration/med_steppe_20261204/plan.json).

    .venv/bin/python -I scripts/med_steppe_world.py search [--resume]
    .venv/bin/python -I scripts/med_steppe_world.py check     # ds8 layouts 1-3: start vs best
    .venv/bin/python -I scripts/med_steppe_world.py maps      # Koppen + nomad chance, start vs best (ds8)
"""
import json, sys
from dataclasses import asdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scripts'))
import numpy as np
from earth_benchmark import load_params
from world_campaign_r71 import SPACE, FIXED, assert_world_only
from local_benchmark_protocol import write_json
from rotclimate import calibrate as C

FOLDER = ROOT / next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--plan=')), 'calibration/med_steppe_20261204')


MODE = json.loads((FOLDER / 'plan.json').read_text()).get('mode', 'medsteppe')


def search(plan, resume):
    base = load_params(ROOT / plan['start']).replace(downsample=plan['downsample'])
    C._set_space(SPACE); enc = C.encode(base)
    fixed = {n: float(enc[C.NAMES.index(n)]) for n in FIXED}
    ctrl = FOLDER / 'start_score.json'
    if not ctrl.exists():
        r = C.evaluate_params(base, MODE, seeds=plan['layouts'], ensemble_objective='climate')
        write_json(ctrl, r); print('start', r['two_target'], flush=True)
    best = C.calibrate(FOLDER / 'world', plan['evaluations'], base, sigma0=plan['sigma'], popsize=plan['popsize'],
                       workers=plan['workers'], seed=plan['seed'], fixed=fixed, mode=MODE, seeds=plan['layouts'],
                       race=0., stds={'north_bearing': 0.05}, resume=resume, ensemble_objective='climate')
    assert_world_only(load_params(FOLDER / 'world/best_params.json'), base)
    write_json(FOLDER / 'best_result.json', best); print('done', best.get('two_target'), flush=True)


def check(plan):
    out = {}
    for tag, path in ([('today', ROOT / plan['baseline'])] if plan.get('baseline') else []) + [('start', ROOT / plan['start']), ('best', FOLDER / 'world/best_params.json')]:
        p = load_params(path).replace(downsample=8)
        r = C.evaluate_params(p, MODE, seeds=[1, 2, 3], ensemble_objective='climate')
        out[tag] = dict(two_target=r['two_target'], accuracy=r['accuracy'], recall=r['recall'],
                        zonefit=r['zonefit_score'], mediterranean=r['mediterranean'])
        print(tag, json.dumps(out[tag]['two_target']), flush=True)
    write_json(FOLDER / 'ds8_check.json', out)


def maps(plan):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from rotclimate.model import ClimateModel, ensemble_mean
    from rotclimate.score import evaluate
    from rotclimate.koppen import CODES, classify, rgb_image
    out = ROOT / 'output/' + FOLDER.name; out.mkdir(parents=True, exist_ok=True)
    rows = {}
    for tag, path in ([('today', ROOT / plan['baseline'])] if plan.get('baseline') else []) + [('start', ROOT / plan['start']), ('best', FOLDER / 'world/best_params.json')]:
        p = load_params(path).replace(downsample=8)
        res = ensemble_mean([ClimateModel(p.replace(beyond_seed=s)).run() for s in (1, 2, 3)])
        ev = evaluate(res); st = ev['monthly']; g = res.grid
        k = classify(st['Tm'], st['Pm'], st['summer'])
        land = g.inmap & g.land
        rows[tag] = dict(k=np.where(land, k, -1), target=g.target, land=land)
        np.savez_compressed(out / f'fields_{tag}.npz', koppen=rows[tag]['k'], target=g.target, land=land)
    tags = [t for t in ('today', 'best') if t in rows]
    fig, ax = plt.subplots(1, len(tags), figsize=(8 * len(tags), 4.6), constrained_layout=True)
    for j, tag in enumerate(tags):
        r = rows[tag]
        ax[j].imshow(rgb_image(r['k'], r['land'], (214, 227, 240)), interpolation='nearest')
        ax[j].contour(r['target'] == 4, [0.5], colors='#1f5fbf', linewidths=1.2)
        ax[j].contour(r['target'] == 2, [0.5], colors='#b00020', linewidths=1.2)
        ax[j].set_xticks([]); ax[j].set_yticks([])
        name = {'today': "Today's world", 'start': 'Search start', 'best': 'Mediterranean + steppe world'}[tag]
        ax[j].set_title(f'{name}: Koppen (blue = painted Mediterranean, red = painted steppe)')
    fig.savefig(out / 'med_steppe_maps.png', dpi=90)
    summ = {}
    for t, r in rows.items():
        for zone, code in (('med', 4), ('steppe', 2)):
            c = np.array(CODES)[r['k'][r['land'] & (r['target'] == code)]]
            summ.setdefault(t, {})[zone] = {x: float(np.mean(c == x)) for x in sorted(set(c))}
    write_json(FOLDER / 'maps_summary.json', summ); print(json.dumps(summ, indent=1))


if __name__ == '__main__':
    plan = json.loads((FOLDER / 'plan.json').read_text())
    dict(search=lambda: search(plan, '--resume' in sys.argv), check=lambda: check(plan), maps=lambda: maps(plan))[sys.argv[1]]()
