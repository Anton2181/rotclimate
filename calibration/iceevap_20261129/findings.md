# e166 sea_ice_evap (2026-11-29)
Sea ice never touched the moisture code: over frozen Hudson Bay the evaporation target was saturation at ~-6 C (SST -1.8 moved
0.18 of the way to -25 C air), ~3x saturation at the air. e166 blends the target toward saturation at min(T_col, SST) by ice cover.
Screen vs r65 (screen1.txt): ie05 S97 0.9999, finalist obj 1.0018; ie10 S97 1.0007, obj 1.0051.
Ungava rain Jan/Feb/Dec: r65 59/52/61 -> ie05 44/39/48 -> ie10 25/23/32 (obs 18/16/29); summer unchanged 21-32 vs 35-64.
Hurts: Okhotsk u2_56n_135e (winter already 5-9 vs 19 mm), Manitoba u_53n_92w, Hokkaido. Cold land is too dry in winter almost
everywhere except Ungava; ice_saturation already 1.0 (full ice-phase). Next: W33 joint refit (plan_W33.json).
