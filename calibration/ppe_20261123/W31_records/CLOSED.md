# W31 CLOSED — no adoption (2026-11-29)

Plan: plan_W31.json (declared before any run). Base r64e + e163c/e161 starting values; 7 knobs.
Wave 1 49 pts (best w1_046 S55 0.9943; base 0.9968). Emulator LOO rmse 0.0002, corr 0.995.
Sensitivity: eddy_heat 0.40, subsidence_warming_land_maxlat 0.30, land_stable_rate 0.11,
maritime_mean 0.07, sst_ocean_lat0 0.06, sst_ocean_offset 0.04, sst_damping_ocean 0.02.
Wave 2 12 pts (predicted 0.9918; achieved 0.9918 — emulator accurate).

M3 finalist vs r64e: every candidate obj > 1 (best w2_003 1.0031, S97 0.9921, penalty 0.0110;
base point 1.0024). Tail regressions persist: Victoria 1.05-1.17, Ungava (u2_59n_76w) 1.05-1.08,
u3_11n_18e / s2_23s_67w ~1.04. Mean gain comes mostly from eddy_heat ~0.85-0.91 and
maritime_mean ~3.7-3.9 (SE Australia/Patagonia), which trades against Victoria.

Two emulator waves used -> closed per policy. Victoria's coastal-winter air (+3.4 C when fed the
observed sea, see southocean_20261129/findings.md) is not fixable by these knobs; it needs a
structural change to how coastal winter air weights the land column vs sea/eddy air.
Carry e161/e163c as parked for r65.
