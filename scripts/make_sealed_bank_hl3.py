"""Meta M2d: a FOURTH sealed bank (looser box rule: 100 km boxes, >= 250 km apart, declared 1 Dec 2026; the 120 km / 400 km rule left no free high-latitude ground after the third bank). As the third bank,, high latitudes again, built ONCE (owner decision 30 Nov 2026: build and declare new banks
as needed). As scripts/make_sealed_bank_hl.py, and also clear of EVERY box of the 30 Nov high-latitude bank
(calibration/sealed_bank_hl_20261130, spent or not). Box names h3_*, clear of every box of all three earlier banks.

    .venv/bin/python -I scripts/make_sealed_bank_hl3.py OUTDIR SEED

(The text below is the 30 Nov builder's.)

The 28 Nov bank (calibration/sealed_bank_20261128) has no unspent scored box poleward of 48 deg (its last B5 boxes are
Antarctic, unscored under policy v9). Same rules as scripts/make_sealed_bank.py (120 km boxes >= 70 % land, clear of
every known region definition, >= 400 km apart, seeded order), and also clear of EVERY box of the 28 Nov bank and its
sentinel (spent or not), at 45-75 N and 45-60 S (no Antarctic land). Bands H1 45-55, H2 55-65, H3 65-75. No sentinel
(the 28 Nov sentinel stays the harm check). Drawn with scripts/bank_draw.py OUTDIR SET 'H2,H3' N note.
"""
import hashlib, json, math, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import audit_sealed_separation as A
from rotclimate import earth
from make_sealed_bank import known_core, dist, LAND_MIN
SIZE, SEP_KM = 100.0, 250.0                       # M2d looser rule

BANDS = dict(H1=(45, 55), H2=(55, 65), H3=(65, 75))
OLD = ROOT / "calibration/sealed_bank_20261128"
HL = ROOT / "calibration/sealed_bank_hl_20261130"
HL2 = ROOT / "calibration/sealed_bank_hl2_20261201"


def main():
    out, seed = ROOT / sys.argv[1], int(sys.argv[2]); half = SIZE / 2
    elev = earth._wc("elev"); land = np.isfinite(elev)
    old = [s for b in json.loads((OLD / "bank.json").read_text()).values() for _, s in b]
    old += list(json.loads((OLD / "sentinel.json").read_text()).values())
    old += [s for b in json.loads((HL / "bank.json").read_text()).values() for _, s in b]
    old += [s for b in json.loads((HL2 / "bank.json").read_text()).values() for _, s in b]
    KB = [A.bounds(r) for r in known_core().values()] + [A.bounds(r) for r in old]
    cand = []
    for hemi, lo, hi in ((1, 45, 75), (-1, 45, 60)):
        for lat in np.arange(lo + 0.5, hi, 1.0):
            for lon in np.arange(-179.5, 180, 1.0):
                r = dict(lat0=float(hemi * lat), lon0=float(lon), width_km=SIZE, height_km=SIZE)
                dlat = half / 111.2; dlon = half / (111.2 * math.cos(math.radians(lat)))
                i0, i1 = int((90 - (r["lat0"] + dlat)) * 12), int((90 - (r["lat0"] - dlat)) * 12)
                j0, j1 = int((lon - dlon + 180) * 12), int((lon + dlon + 180) * 12)
                if j0 < 0 or j1 > land.shape[1] or i0 < 0 or i1 > land.shape[0]: continue
                if land[i0:i1, j0:j1].mean() < LAND_MIN: continue
                if any(A.overlap(A.bounds(r), kb) for kb in KB): continue
                cand.append(r)
    rng = np.random.default_rng(seed); pick = []
    for i in rng.permutation(len(cand)):
        c = cand[i]
        if all(dist(c, p) >= SEP_KM for p in pick): pick.append(c)
    band = lambda r: next(b for b, (lo, hi) in BANDS.items() if lo <= abs(r["lat0"]) < hi)
    name = lambda r: f"h3_{abs(int(r['lat0']))}{'n' if r['lat0'] > 0 else 's'}_{abs(int(r['lon0']))}{'e' if r['lon0'] >= 0 else 'w'}"
    bank = {b: [] for b in BANDS}
    for r in pick:
        b = band(r); bank[b].append([name(r), dict(r, band=b, note=f"fourth (high-latitude, 100 km) sealed bank seed {seed}")])
    out.mkdir(parents=True, exist_ok=True)
    (out / "bank.json").write_text(json.dumps(bank, indent=1) + "\n")
    (out / "sentinel.json").write_text(json.dumps({}, indent=1) + "\n")
    (out / "ledger.json").write_text(json.dumps(dict(draws=[]), indent=1) + "\n")
    h = hashlib.sha256((out / "bank.json").read_bytes()).hexdigest()
    (out / "commitment.txt").write_text(h + "  bank.json\n")
    print(len(cand), "free boxes;", len(pick), "picked;", {b: len(v) for b, v in bank.items()}, "bank;", h[:16])


if __name__ == "__main__":
    main()
