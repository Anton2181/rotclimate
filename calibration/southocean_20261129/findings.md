# e163/e163b/e163c: Southern Ocean zonal sea (follow-up, not yet adopted)

The mirrored EBM sea at 40-60 S vs WOA18 zonal: 2-4 C too cold, a 5.7 C swing at 50 S (WOA 2.4), and below freezing
most of the year at 55-60 S. That is the root of G4 (southern Patagonia / Tierra del Fuego cold) and of e162's runaway.
- screen1 (no latitude limit): NZ 0.90, u2_52s_71w 0.93, Cape 0.93; but Victoria 1.34-1.42, SW/E Australia 1.14-1.16,
  S Brazil 1.05-1.07. S97 0.999-1.001.
- screen2 (sst_ocean_lat0): at lat0 44, S97 0.9985, u2_52s_71w 0.917, NZ 0.963, Patagonia 0.986, Victoria 1.121 (finalist obj 1.006).
  With e162 at 4: S97 0.9899, obj 0.9982. Victoria (already +1.1 C warm) is the blocker: its pad holds the 40-45 S sea.
Next: fix Victoria's own warm bias, or give the sea term a regional-distance gate, then refit e163 on top of e162.

## screen3 vs r64e (start latitude 44 / 47)
l44: S97 0.9984, Victoria 1.121. l47: 0.9984, Victoria 1.048. l47s (0.5, +4.0, 47): 0.9979, Victoria 1.066.
Southern Patagonia u2_52s_71w 0.909-0.925, NZ 0.959-0.974.
Finalist (see finalist lines below): obj > 1. PARKED.
Victoria's own bias (r64e taps): in winter its air sits near the sea (Jul air 10.9, sea 10.5, land column 3.4; obs 8.1),
so the coast is too maritime. In summer the model sea is ~2-3 C warmer than Bass Strait.
Fix Victoria's maritime blend first, then retry e163 (include it in the r65 joint refit).
l47          obj 1.0008  S97 0.9984  penalty 0.0024  worst victoria 1.048 california 1.000 iberia 1.000
l47s         obj 1.0012  S97 0.9979  penalty 0.0033  worst victoria 1.066 california 1.000 iberia 1.000
finalist: l47

## Victoria: offsetting errors (29 Nov, r64e taps, sea-level equivalent; the region runs mirrored, so index 0 = July)
air - obs_sl: Jul +1.6, Aug +0.7, Jan +1.1, Dec +1.2, Jun +1.8. The model sea at the region is 10.5 C in July against WOA 15.0.
With sst_source="observed", the air runs +3.4 C (Jul) to +1.9 C (Jan). So the local land/air physics is too warm, and a sea
that is too cold hides it. Without eddy heat (eddy_heat 0), Jul is +0.7 but Jan is +1.7. The cause is partly winter warmth
mixed sideways from the Australian interior.
Any correct warming of the southern sea (e163) will therefore hurt Victoria until its coastal winter is fixed: the real
Victorian winter is held cold by Southern Ocean fronts and clear-night land cooling, and the model's land column there (3.4 C in July)
is weighted too little against the eddy and sea air. This is a structural item for r65.

## W31 per-region regression (61 runs, standardised knob effects on s_i; scripts/ppe_region_regress.py)
victoria: sst_ocean_lat0 -0.045/SD, sst_ocean_offset +0.035; coastal knobs ~0. Ungava: eddy_heat -0.029 (keep 1.0).
u3_11n_18e: subsidence_warming_land_maxlat -0.020 (low maxlat hurts the Sahel). Next screen: lat0 50-52 (so50).

## Lat0 50 S (screens 4-5 vs r64e): passes M3, fails dev6 on power -> PARKED for r65
Finalist l50xx (damping_ocean 0.6, offset 7.5, lat0 50): obj 0.9975, S97 0.9970; u2_52s_71w 0.897 (bias -2.72 -> -0.94),
NZ 0.924 (-0.63 -> +0.07); worst harm Victoria 1.006. dev6: S 0.9970, q95 1.0003 -> FAIL (q95 < 1 needed).
All six 49-52 S variants: q95 1.0000-1.0002, P <= 0. The gain sits in 2-3 of 97 regions, so the bootstrap cannot pass.
Side effect: u2_52s_71w rain 692 -> 933 mm (obs 749): the warmer sea over-feeds the Andes' lee; the rain-per-moisture
there is high. Carry e163c at lat0 50 into the r65 joint refit (where pooled gains can carry it).
