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
