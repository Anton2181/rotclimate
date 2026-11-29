# e156 energy-limited wet cooling (28 Nov 2026, vs r64b)

r64b's cold interiors are damped: Oct-Jan 4-9 C too warm (Okhotsk inland, Amur, Yukon, Hudson lowland)
and Apr-Jul 2-5 C too cool (Middle Volga Apr -5.2, Jul -3.0; prairies, Yukon, Okhotsk Jul -3 to -4).
The v8 wet_cooling term takes wet_cooling x wetness x max(T - annual mean, 0): largest where the swing is
largest (5-7 C off the Volga's June-July in r55). Evaporation is energy-limited; e156 caps the cooling
at wet_cooling_cap K x wetness x sunshine / 480 W m-2 (0 = off).

Screen 1 (screen1.log), S97 vs r64b; finalist obj (finalist.py):
  wc3 1.0023 obj 1.0447 | wc5 0.9943 [0.9895,0.9995] obj 1.0075 (Ungava 1.115) | wc8 0.9966 [0.9947,0.9985] obj 0.9980
wc5 helps alps 0.918, middle_volga 0.922, british_isles 0.926, E Europe 0.949, prairies 0.956, Pacific NW 0.959;
hurts the warm-biased east: u2_59n_76w 1.115, s3_56n_124e 1.050, u2_58n_95e 1.040, u_53n_92w 1.039.

Screen 2 (screen2.log): wc6 0.9940 obj 0.9987 | wc5i3 (+snow_inversion 3) 0.9894 obj 1.0080 | wc6i2 0.9901 obj 0.9981.
Finalist (finalist.py over all six): wc8 obj 0.9980 (wc6i2 0.9981 essentially tied; rule picks wc8).
Gates vs r64b: dev6 PASS (0.9966, q95 0.9985); fine28 0.9988 PASS; sentinel S 1.0055, max sn_69n_156e 1.076 PASS.
Sealed MM declared (declaration_MM.json) before the draw.

Sealed MM per box (s, T mae r64b->wc8, annual bias):
  bk_25n_63e   1.000  T 2.86->2.86  bias -2.86->-2.86
  bk_50n_75w   0.985  T 2.17->2.14  bias +2.03->+2.06
  bk_58n_102w  0.967  T 2.11->1.97  bias +0.65->+0.80
  bk_38n_99e   1.000  T 2.56->2.56  bias +2.33->+2.33
  bk_53n_135e  0.974  T 2.65->2.53  bias +2.12->+2.34
  bk_62n_107w  1.083  T 4.07->4.01  bias +3.07->+3.32
  bk_29n_114w  1.000  T 2.32->2.32  bias +0.75->+0.75
  bk_48n_82w   1.001  T 1.97->1.99  bias +1.97->+1.99
  bk_63n_141e  0.970  T 8.83->8.43  bias +4.62->+5.03
  bk_35n_82e   1.000  T 2.28->2.28  bias +2.15->+2.15
  bk_52n_93e   1.023  T 1.74->1.85  bias -0.30->-0.16
  bk_61n_88e   0.961  T 2.59->2.34  bias -1.92->-1.65

## e128 snow_inversion on top of r65 (screen_inv_on_r65.log)
i1 S97 0.9976 obj 1.0005 | i2 0.9960 obj 1.0030 | i3 0.9951 obj 1.0075 -> none passes M3 (obj < 1).
Same dipole as 25 Nov: helps the warm east (u_53n_92w 0.926, s3_56n_124e 0.930, u2_56n_135e 0.937, u2_49n_93w 0.939)
and cools the cold west further (kazakh_steppe 1.041, u2_58n_95e 1.033, middle_volga 1.031, bc_coast 1.024).
The inversion needs a discriminator (clear dry anticyclonic winter air in the east vs cloudy Atlantic-fed west).

## e157 cloud-gated inversion on r65 (screen_inv_cloud_on_r65.log)
Model cloud cover Nov-Jan: helped east 0.47-0.67 (u_53n_92w, s3_56n_124e, u2_49n_93w), u2_56n_135e 0.55-0.76;
hurt west: Middle Volga 0.59-0.79, Kazakh 0.42-0.74, but Krasnoyarsk (u2_58n_95e) only 0.47-0.54 (clear).
i3c1 S97 0.9972 obj 1.0001 | i5c1 0.9958 obj 1.0016 | i6c13 (inv 6, cloud 1.3) 0.9965 obj 1.0000.
The gate cuts the Kazakh/Volga harm (1.04 -> 1.01) but Krasnoyarsk stays 1.03: no candidate reaches obj < 1.
CLOSED; e157 stays off. Krasnoyarsk's winter is clear in the model yet not inverted enough in reality (or its
cold bias has another cause: spring -) — needs its own stage diagnosis before the inversion can be adopted.

## Far-north winter warm bias under r65: Okhotsk inland u2_56n_135e stage breakdown
land_eq now matches the observed sea-level-equivalent winter (Jan -27.4 vs -28.6, Nov -16.4 vs -19.8, Oct -4.0 vs -4.4);
the AIR stage adds +3.5 to +4.4 C Oct-Jan (Jan -23.0, Nov -12.2, Oct -0.5) and takes 2 C off July.
sea_ice_land_gate 3 + sea_ice_broad_km 300 on r65: air unchanged (Jan -23.2): the frozen Okhotsk sea is not the cause.
The winter excess is advected/mixed air with weak winter land coupling (~30 days): the stagnant air under the
Siberian high that makes the real cold pole is missing (winter surface winds too strong or the mixing too wide).
Next lever to build: a winter anticyclone wind damping over cold snow-covered land (world-legal: from the model's
own cold-air pressure), screened against the cold west (Volga, Kazakh, Krasnoyarsk), which shares the same air stage.

## e158 cold-pole stagnation on r65 (screen_e158.log) — CLOSED, off
Probe (u2_56n_135e, cold_stagnation 0.5): Jan air -23.0 -> -25.3, Dec -19.8 -> -21.9 (obs_sl -28.6, -27.4).
Screen vs r65: cs1 S97 0.9983 obj 1.0161 | cs1t10 0.9983 obj 1.0279 | cs2t10 1.0007 obj 1.0457 | cw5t10 (wind 0.5)
1.0012 obj 1.0061. Coupling helps the cold poles (u2_56n_135e 0.886, s3_56n_124e 0.909, u_53n_92w 0.926,
Manchuria 0.961) but hurts bc_coast 1.169 and Krasnoyarsk u2_58n_95e 1.119, Kazakh 1.041, Volga 1.023: there the
land equilibrium itself is too cold in winter and the coupling pulls the air down to it. Wind damping alone does
nothing useful. Conclusion: the shared binding error is a too-cold winter LAND EQUILIBRIUM in the west (BC,
Krasnoyarsk, Kazakh, Volga) — fix that first (stage breakdown of u2_58n_95e / bc_coast), then e128/e157/e158
(all off, all help the east) become adoptable.

## Krasnoyarsk u2_58n_95e stage breakdown under r65 (the binding west box)
          Jan    Mar    Apr    May    Jul    Nov
land_eq -27.2  -19.2   -8.4    2.0   15.7  -16.9
air     -22.4  -16.2   -6.8    3.3   17.4  -12.4
obs_sl  -22.3   -9.6   -0.0    7.9   18.7  -11.3
Winter: land_eq 5 C too cold, the air stage's +4.8 C mixing makes it right. Okhotsk inland gets the SAME
continental cooling (-10 K vs zonal in Jan) and the same +4.4 C air mixing, but there reality is the cold pole:
the discriminator is circulation (Atlantic-fed westerly advection in central Siberia vs a stagnant high in the
east), not the land column. Any land/inversion/stagnation term moves both together (hence e128/e157/e158 fail).
SPRING is Krasnoyarsk's real error: March -6.6 C, April -6.8, May -4.6 (air vs obs_sl). The continental stage
removes 7.2 K (Mar) / 5.0 K (Apr) from the zonal column; snow albedo only ~1 K. Okhotsk's March is right with the
same continental removal, so again a west-east circulation difference (spring warm advection from the SW).
Needed (not built): a winter-spring westerly warm advection that reaches central Siberia but stops at the
Yablonovy/Stanovoy divide — e.g. the heat wind's westerly component held over the continent east only to where
the model's own Siberian-high pressure peaks. Multi-session task; logged as the lead for the cold-interior dipole.

## Observed-wind test (29 Nov, r64c): the dipole is NOT the surface circulation
wind_source="observed" (NCEP 1991-2020 sig995 monthly winds for heat and water; NCEP cache re-downloaded via
scripts/prepare_ncep_reference.py --download). Air stage, C:
                    Jan    Feb    Mar    Apr    May    Oct    Nov    Dec
Krasnoyarsk model -22.4  -21.4  -16.2   -6.8    3.3   -1.3  -12.4  -19.3
            obsW  -19.7  -19.2  -14.7   -6.3    3.5   -0.9  -10.7  -16.6
            obs   -22.3  -19.7   -9.6   -0.0    7.9   -1.2  -11.3  -19.1
Okhotsk     model -23.0  -22.0  -16.3   -5.7    4.4   -0.5  -12.2  -19.8
            obsW  -23.6  -22.7  -17.0   -6.4    3.9   -0.6  -12.5  -20.3
            obs   -28.6  -24.2  -15.1   -2.9    6.4   -4.4  -19.8  -27.4
Observed winds remove < 1.5 C of the 6-7 C spring cold in Krasnoyarsk and none of Okhotsk's 4-8 C Oct-Dec warmth.
The "spring warm advection" lead above is withdrawn. Both errors sit in the continental stage's timing: the
cold-pool centre shift (continental_mean 6.5 x dark x pole_land x chi) is applied year-round, so Krasnoyarsk's
March still loses 7.2 K vs zonal while reality has land at about the zonal value by March, and Okhotsk's autumn
gets none of its early cold pool. First harmonic phase: air 8-9 days later than obs in both.
Next: e130 continental_mean_season with a NEGATIVE lag (-60..-120 d), i.e. a sine-shaped weight, less in spring
and more in autumn (e130 was rejected at lag 0, which only deepened midwinter). calibration/coldpool_20261129.
