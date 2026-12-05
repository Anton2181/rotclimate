# NE Siberia winter warm bias under r69: diagnosis (30 Nov 2026), no adoption

Interior boxes (bk_60n_135e, bk_62n_126e, bk_66n_111e, bk_67n_120e, bk_67n_140e, bk_63n_167e): Oct-Mar +4..+13 C,
Jun -3..-7 C; seasonal range 8-15 C too small (obs 50-57 C, model 41-45 C). Coldest month at 60-62 N: model -27..-29,
obs -39..-40; at 67-69 N the model reaches -34..-37 (no hard floor, a latitude-bound cold).

Range error over 45-75 N boxes is compressed toward a model range of ~40-45 C: Yakutia -8..-15, Alaska/NW Canada
interior -5..-10, but the southern Siberian highland basins (Altai/Sayan/Tuva 45-55 N, obs 32-34) +5..+8 and the
Mackenzie bk_66n_124w +4.5.

Single-box probes (retired_d boxes; T monthly MAE):
  continental_depth 0.8:   Yakutia 4 boxes mean 5.00 -> 3.96
  land_amplitude 1.1:      5.00 -> 3.83 (global knob)
  continentality 0.6:      5.00 -> 4.35;  land_heat_capacity 0.7: 4.85
  continental_depth 0.8 + _lat 45: bk_60n_135e 5.45->4.84, bk_66n_111e 4.17->3.40, Altai bk_50n_82e 2.37->1.79,
     BUT Mackenzie bk_66n_124w 2.67->3.22, Mongolia 1.31->1.56.
Candidate separators tested and rejected:
  west fetch 5100/8500/12000 km (earth.fetch_at): Mackenzie 0.84-0.89 >= Yakutsk 0.74-0.82 (fetch wraps over Bering);
  distance to winter-open sea (WOA18 min SST > -0.5): no relation (Altai 2000 km +7.7, Yakutia 1200-1600 km -10..-15).
Next lead: an east-Siberian-High winter term (a world-legal anticyclone strength from the model's own winter cold
pool over the largest landmass), or leave to the r70 joint refit. Not a transferable gain for small world maps.

## Sea-side follow-ups (30 Nov 2026), all no adoption
Model seas on NE Siberian maps are far too warm (Laptev map Aug 14.2 C vs WOA 4.0, Nov 7.5 vs -0.4; Okhotsk Oct-Dec
+4..+6 C; Anadyr never freezes). Sources: e180 gateway heat (+3 C on the Laptev map: gateway_lat0 64 x f_band 1.14 = 73 N,
so the Laptev Sea is its own "entrance") and the enclosed-sea land pull (Tl over the sea 36.8 C in August).
New terms, all default off: e187 chi_ice (frozen sea as land in chi; Bering boxes < 0.1 C, Baffin better, Ungava worse),
e188 inland_sea_polar_lat (no land effect), e189 gateway_sea_path / e189b gateway_entry_eq (0.5 zeroes the Laptev weight).
BUT the scored land does not respond to those sea temperatures: bk_67n_140e T mae 5.27 with gateway_heat 0, 45 or 90
(N Norway 6.09 -> 2.43 between 0 and 90). Screen e189b q4/q5 vs r69: S142 1.0000 exactly. The sea warmth is not what
keeps Yakutia/Kolyma warm; the cause is on the land side (continental winter cold at 60-67 N).

## Siberian-High lead tested (4 Dec 2026, r71), no mechanism
Model winter anticyclone (last_pres at year end, land mean, Pa): Yakutia bk_62n_126e 2392, bk_67n_140e 1545,
bk_66n_111e 1662; West Siberia bk_57n_84e 2348, bk_58n_60e 2001; Canada bk_66n_124w 587, bk_62n_122w 735. The model's
high is as strong over West Siberia (too cold all year, range right) as over Yakutia (Oct-Feb +5..+12 C, range -7 C),
so a cooling term keyed to the model's own high cannot separate them. Remaining untested separators: terrain
enclosure of the Lena / Yana / Indigirka basins (valley inversions: Verkhoyansk, Oymyakon) and the winter Atlantic
storm path (West Siberia under the Atlantic track, East Siberia not) - the latter would need a storm-track term
like e198 on the land side.

## West Siberia gets no winter storms (4 Dec 2026, r71 trace) -> design for e200
Model storm index Nov-Mar: bk_58n_60e 0.00-0.15, bk_57n_84e 0.00-0.07 (as Yakutia 0.00); winter rain 1.5-3 mm/month
(Urals / W Siberian stations ~20-25). The zonal band sits near 45 N in winter and e48 cold_high_storms removes what
is left under the model's high, which is as strong over W Siberia as over Yakutia. Real: Atlantic cyclones run
NE past Norway and on to the Urals / W Siberia in winter; the Siberian High blocks them east of ~90 E. This explains
West Siberia's year-round cold and dry winters AND why every continentality increase that fixed Yakutia overcooled
West Siberia: the missing separator is the Atlantic winter storm path over land, not land fetch or pressure.
e200 design (not built): the e198 open-subpolar-basin storm weight (west side off: the Norwegian / Barents seas)
carried downstream along the westerlies with exp(-distance / ~2,500 km), applied after e48 (cyclones keep their own
track under a cold high). Regional maps (1,100 km margin) cannot see the Norwegian Sea from 60 E, so earth.py must
supply it off-grid like chi_far (a global "upwind subpolar-sea" field, world-legal as the world grid computes it
itself). Then refit continentality / continental_mean jointly (W46-style PPE), since W Siberia would warm.

## e200 westerly_storm built and probed (4 Dec 2026) - NEGATIVE, default off
Storm floor = k x upwind sea share (2,000 km memory, off-grid via chi_far), 48-72 deg, after e48.
| box | r71 T / Ploss | k 1.5 | k 3 |
|---|---|---|---|
| W Siberia bk_58n_60e | 4.11 / 0.351 | 4.06 / 0.318 | 4.03 / 0.277 |
| W Siberia bk_57n_84e | 2.47 / 0.438 | 2.33 / 0.437 | 2.25 / 0.430 |
| Yakutia bk_62n_126e | 4.15 / 0.165 | 4.26 / 0.163 | 4.34 / 0.160 |
| Yakutia bk_67n_140e | 4.49 / 0.234 | 4.62 / 0.224 | 4.75 / 0.217 |
| Yakutia bk_66n_111e | 3.79 / 0.250 | 4.05 / 0.231 | 4.26 / 0.211 |
| Mackenzie bk_66n_124w | 3.19 / 0.323 | 3.18 / 0.258 | 3.17 / 0.199 |
| bk_62n_122w | 2.83 / 0.376 | 3.22 / 0.303 | 3.43 / 0.252 |
| British Isles | 1.12 / 0.352 | 1.14 / 0.475 | 1.15 / 0.964 |
| N Norway bk_69n_20e | 1.31 / 0.205 | 1.30 / 0.218 | 1.98 / 0.490 |
| BC coast | 1.84 / 0.453 | 2.09 / 0.363 | 2.33 / 0.503 |
Rain improves inland, but the storms' eddy heat warms Yakutia's already-warm winters (its upwind sea share is small
but not zero) and West Siberia's year-round cold barely moves: West Siberia's cold is not storm-limited. The
storm path is not the temperature separator either. Remaining untested: valley enclosure (Lena / Yana / Indigirka
inversions), which would also deepen the Altai / Tuva basins whose range is already 5-8 C too large.

## Valley enclosure lead: already in r71 (4 Dec 2026)
e176 snow_inversion_basin_m is adopted and fitted in r71 (500 m, 209.5 km, flat share 0.13, cloud 0.6, open 0.5).
With pressure (e48 / model high), land fetch, distance to open sea, sea warmth (e187-e189), storm path (e200) and
valley depth (e176) all tested, no remaining physical separator between Yakutia and West Siberia / Mackenzie is
known. Further NE Siberia work needs new observations (e.g. reanalysis 2 m vs 850 hPa winter inversion strength,
cloud cover) to locate the missing process.

## NCEP reanalysis check (4 Dec 2026): Yakutia's cold is in the free air, not the inversion or the cloud
NCEP/NCAR LTM (psl.noaa.gov thredds ncep.reanalysis.derived: surface/air.sig995.mon.ltm, pressure/air.mon.ltm level
850, other_gauss/tcdc.eatm.mon.ltm), DJF:
| point | sfc (sigma .995) | 850 hPa | 850 - sfc | total cloud |
|---|---|---|---|---|
| Yakutsk 62N 130E | -31.5 | -24.3 | +7.2 | 42 % |
| Verkhoyansk 67N 133E | -32.5 | -23.7 | +8.8 | 48 % |
| Kolyma 66N 150E | -27.7 | -24.1 | +3.5 | 71 % |
| W Siberia 58N 60E | -13.1 | -11.0 | +2.1 | 48 % |
| W Siberia 57N 84E | -16.2 | -14.0 | +2.2 | 45 % |
| Mackenzie 66N 124W | -20.2 | -15.2 | +5.0 | 46 % |
| NW Canada 62N 122W | -17.1 | -13.3 | +3.8 | 53 % |
| Yukon 63N 136W | -15.1 | -12.6 | +2.5 | 55 % |
Yakutia's 850 hPa air is 10-13 C colder than West Siberia's and 9 C colder than the Mackenzie's; the extra
surface inversion adds only ~5 C, and cloud does not separate (42-48 % in both). So the model's missing piece is
the cold winter AIR MASS over East Siberia (the tropospheric cold pole), i.e. too much maritime heat reaching the
mixed air the heat solve carries, not the 2 m layer (e128 / e176 work on that layer and are already fitted). The
separator to build: the decay of advected ocean heat in the mixed air along the winter flow path (Atlantic air
reaches West Siberia at 850 hPa; East Siberia is fed by air that has crossed 5,000+ km of snow or the frozen Arctic).
A test: the model's winter mixed-air temperature against NCEP 850 + a standard lapse at these points.

## Model air mass vs NCEP, and the inversion probes (4 Dec 2026)
Model DJF station air with / without the surface-only terms (e128 inversion + e193c pack layer), vs obs station and
NCEP 850 hPa: Yakutia bk_62n_126e -28.4 / -24.6 (obs -36.4, 850 -24); bk_67n_140e -35.4 / -24.2 (obs -38.4); West
Siberia bk_58n_60e -19.1 / -18.5 (obs -13.5, 850 -11), bk_57n_84e -20.7 / -20.6 (obs -17.1, 850 -14); Mackenzie
bk_66n_124w -27.7 / -18.4 (obs -24.2). So: Yakutia's mixed air is about right and its 2 m inversion too weak at 60-62 N
(3.8 C vs ~12 C observed station - 850 hPa); West Siberia's mixed air is 5-7 C TOO COLD (a separate error; this is why
every Yakutia fix overcooled West Siberia). NCEP DJF wind: Yakutia 1.4-1.5 m/s, West Siberia 2.1-3.1.
Probes (T monthly MAE): snow_inversion_s 40 -> 80: Yakutia 4.15->3.24, 5.24->4.00, 3.79->3.43, 4.49->3.79; NW Canada
2.83->2.41; West Siberia 4.11->4.84, 2.47->3.18, 2.20->2.51; Kazakh 1.39->1.48 (finalist penalty would sink it).
+ snow_inversion_cloud 1.0: both sides scale down together (model winter cloud does not separate either).
e202 snow_inversion_calm (model wind calm share raises the flat-ground inversion weight; default off): no effect at
3-14 m/s thresholds except bk_66n_111e (3.79 -> 2.81) - the valley weight is already full in most boxes.
Order of work: first fix West Siberia's too-cold winter air mass (Atlantic heat in the mixed air, NCEP 850 -11..-14
vs model -18..-21), then raise snow_inversion_s toward 80 in a joint refit.

## e203 continental_mean_sea screen (4 Dec 2026) - NEGATIVE, default off
Full screens vs r71 (continental_mean_sea 4, crest 800 m): c1 alone S142 1.0119 dev6 q95 1.030 finalist 1.138;
c2 + snow_inversion_s 80: 1.0002 / 1.018 / 1.115; c3 + continental_mean 8.0: 0.9943 / 1.010 / 1.091. All fail.
Gains where intended: bk_58n_60e 4.11 -> 2.89, bk_60n_70e 2.20 -> 1.61, bk_57n_84e 2.47 -> 1.93, bk_62n_126e
4.15 -> 3.13 (c3), u2_56n_135e 2.81 -> 2.08, SW Greenland 3.53 -> 1.92-2.16, bk_43n_105w 3.83 -> 2.77.
Harm: the Hudson Bay ring warms 1.3-2.2 C (u2_59n_76w 1.45 -> 2.82-3.19, u_53n_92w 1.73 -> 3.19-3.60, u2_49n_93w,
bk_60n_95w 2.63 -> 4.14-4.87, bk_65n_68w, nova_scotia 1.68 -> 2.83). Cause: the upwind sea share counts Hudson Bay
(frozen Nov-Jun, a cold source) as ocean air. Next: count only sea the model keeps ice-free in winter (the model's
own ice in the upwind ray, cached after spin-up), then re-screen c3.

## e203c/e203d: ice-aware and lake-aware upwind sea share (4 Dec 2026, negative)

- e203c (`continental_mean_sea_ice`, `_ice_full`): counts the model's running-max sea ice as land in the e203 sea share. The model's Hudson Bay ice max is only 0.4–0.7, so even with ice_full 0.3 the Hudson-ring weights barely move (u2_59n_76w 0.28, u_53n_92w 0.15, bk_60n_95w 0.36 with sea 10 / km 1200 / crest 800).
- e203d (`continental_mean_sea_lake_km2`): enclosed water bodies smaller than the threshold that the map edge doesn't cut count as land. At 300 000 km² with sea 4 / crest 800 / ice 0.3, the weights were u2_59n_76w 0.53, u_53n_92w 0.32, bk_60n_95w 0.53, bk_58n_60e 0.27, bk_57n_84e 0.64, bk_62n_126e 0.91. The Hudson ring is still faded as hard as West Siberia, so the fade can't separate them.
- Conclusion: an upwind-sea fade can't tell Hudson Bay from the Kara/Barents fetch west of the Urals. Both are high-latitude seas that freeze in winter. Both flags stay in the code, default off. The next idea is a barrier-aware off-grid west fetch, or to drop e203 and attack Yakutia's inversion directly.

## Which term cools West Siberia's winter (4 Dec 2026, r71, DJF mean, one term off at a time)
| term off | bk_58n_60e (obs -13.5) | bk_62n_126e (obs -36.4) |
|---|---|---|
| none (r71) | -19.1 | -28.4 |
| continental_mean 0 | -16.4 (+2.7) | -24.9 (+3.5) |
| continental_depth 0 | -17.8 (+1.3) | -25.3 (+3.1) |
| continentality 0 | -14.5 (+4.6) | -22.3 (+6.1) |
The advected continentality widening (e1/e33, amp = 1 + k (chi - 0.5)) is the largest single winter cooling in
West Siberia (4.6 C of the 5.6 C error) and nearly as large there as in Yakutia: the model's chi does not separate
the two (Atlantic air aloft, Earth's real separator, is not in chi). continental_mean and continental_depth already
separate somewhat (they cool Yakutia 1.3-2.4x more). Next lead: a winter-weighted chi that counts open (unfrozen)
upwind sea with a longer memory than CONTINENTAL_FETCH_DAYS, for the widening only.

## The model's land-crossed air share (chi) by month (4 Dec 2026, r72)
| box | Jan | Apr | Jul | Oct | Dec |
|---|---|---|---|---|---|
| West Siberia bk_58n_60e | 0.82 | 0.87 | 0.92 | 0.83 | 0.80 |
| Yakutia bk_62n_126e | 0.98 | 0.99 | 1.00 | 0.99 | 0.98 |
| Mackenzie bk_66n_124w | 0.97 | 0.90 | 0.91 | 0.97 | 0.86 |
| Hudson ring u2_59n_76w | 0.62 | 0.61 | 0.55 | 0.63 | 0.65 |
In winter chi does separate West Siberia (0.80-0.82) from Yakutia (0.98), but the linear widening
1 + 0.29 (chi - 0.5) turns that into only 1.09 vs 1.14. The Mackenzie (too cold already, -27.7 vs -24.2) sits with
Yakutia (0.86-0.97). Caveat on the term-off table above: continentality 0 also switches off every chi-based term
(e151 phase, chi in continental_mean, chi_dry), so its +4.6 C overstates the widening itself.

## Widening-only and e203e warm-sea share (4 Dec 2026), NEGATIVE
- Widening isolated (continentality 0.001 keeps chi and every chi-gated term on): DJF bk_58n_60e -19.1 -> -17.7,
  bk_62n_126e -28.4 -> -26.7, bk_66n_124w -27.7 -> -27.2. West Siberia's 5.6 C cold splits continental_mean 2.7,
  widening 1.4, continental_depth 1.3; none separates it from Yakutia.
- e203e continental_mean_sea_sst_full (on-map sea counts by its yearly-minimum model SST above -1.8 C; default off), with
  sea 4 / crest 800 / sst_full 4: weights unchanged from e203d (u2_59n_76w 0.55, u_53n_92w 0.32, bk_60n_95w 0.54 vs
  West Siberia 0.27-0.64). DJF: bk_58n_60e -17.3 (obs -13.5), Yakutia -28.3 (-36.4), Mackenzie -27.2 (-24.2),
  u2_59n_76w -19.6 (-21.5), u_53n_92w -12.5 (-20.0, 7.5 C too warm). The Hudson-ring sea share comes from BEYOND the
  map (chi_far, the observed 1,700 km land share, which counts Hudson Bay and the Pacific behind the Rockies as sea),
  so no on-map sea weighting can remove it. The e203 family is closed unless chi_far itself gets a winter-ice-aware,
  barrier-aware version (Earth-only data; a world map has no off-map ice), which would not be world-legal.
- Remaining NE Siberia lever: Yakutia's too-weak 2 m inversion (snow_inversion_s 80) once West Siberia stops
  getting colder with it. Open.

## e205 snow_inversion_cold (5 Dec 2026, r71 params) - NEGATIVE, default off
Extra snow-inversion cooling scaled by how far T is below snow_inversion_cold_c (-20 C), 10 C to full.
DJF mean model (obs): baseline / k 1.5 / k 3 / k 3 with cold_c -22
| box | base | 1.5 | 3 | 3,-22 | obs |
|---|---|---|---|---|---|
| Kolyma bk_67n_140e | -35.4 | -41.4 | -47.3 | -42.2 | -38.4 |
| Yakutia bk_62n_126e | -28.4 | -30.9 | -33.4 | -31.1 | -36.4 |
| Aldan bk_60n_135e | -27.2 | -28.7 | -30.1 | -28.6 | -37.6 |
| W Siberia bk_58n_60e | -19.1 | -19.1 | -19.1 | -19.1 | -13.5 |
| Mackenzie bk_66n_124w | -27.7 | -27.7 | -27.7 | -27.7 | -24.2 |
| Ungava u2_59n_76w | -23.1 | -23.2 | -23.4 | -23.2 | -21.5 |
A temperature-keyed cooling feeds back on itself: the box with the smallest error (Kolyma, +3 C) gets the largest push
(-12 C at k 3), the worst box (Aldan, +10 C) the smallest (-3 C).

## Terrain enclosure as separator (5 Dec 2026) - NO
56 km grids, land mean: relief = max elevation within 300 / 600 km minus elevation; crest-elev = lowest crest from sea
minus elevation. DJF bias: W Sib -5.6, Yakutia +8.0, Aldan +10.4, Kolyma +3.0, Mackenzie -3.5, Ungava -1.6, N Ontario
u_53n_92w +7.5 (that run had e203e on). Relief300: 324 / 1054 / 1508 / 1000 / 1361 / 356 / 145. Mackenzie is as walled
in as Yakutia but too cold; N Ontario is flat but warm. Crest-elev 27 / 32 / 497 / 300 / 113 / 25 / 16: no ordering.
Not a separator. Status: NE Siberia stays open; leading untested idea is the joint r80 refit.

## Winter cloud as separator (5 Dec 2026, r72 params) - NO
cloudprobe.py: model DJF cloud fraction fc vs the same formula fed with WorldClim prec/tavg/vapr ("formula-obs").
| box | DJF bias | fc model | fc formula-obs | rh model | rh obs |
|---|---|---|---|---|---|
| Kolyma bk_67n_140e | +3.0 | 0.42 | 0.69 | 0.73 | 0.82 |
| Yakutia bk_62n_126e | +8.0 | 0.54 | 0.72 | 0.79 | 0.84 |
| Aldan bk_60n_135e | +10.4 | 0.59 | 0.91 | 0.81 | 0.94 |
| W Siberia bk_58n_60e | -5.6 | 0.64 | 0.61 | 0.83 | 0.76 |
| Mackenzie bk_66n_124w | -3.5 | 0.55 | 0.61 | 0.77 | 0.78 |
| Ungava u2_59n_76w | -1.6 | 1.00 | 0.86 | 1.00 | 0.90 |
The model already has LESS winter cloud over Yakutia/Aldan than over West Siberia (right direction, close to real
satellite cloud under the Siberian High), so the warm bias is not a cloud-longwave excess. The formula-obs rh is higher
in the warm-biased boxes only because the real air is colder (lower saturation); that is a symptom of the bias, not a
cause. Cutting Yakutia's cloud further would cool it slightly but the term has no handle that spares Kolyma
(already lowest cloud, +3.0). Not a separator.
