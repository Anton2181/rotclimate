# e128 snow inversion re-screen on r66, policy v9 pool (142)

Screen 1 (snow_inversion_s 200): si4 S 0.9779 obj 1.0354; si8 0.9790 / 1.1130; si8c (cloud 0.7) 0.9772 / 1.0342;
si12c 0.9753 / 1.0672. Arctic tundra boxes gain 16-25 % (bk_66n_124w, bk_66n_114w, bk_64n_177e, bk_66n_97e), but
already-cold W Siberia and Ungava lose (u2_58n_95e, bk_60n_70e, bk_57n_84e, u2_59n_76w: 1.2-1.8). Same east/west trade
as 25 Nov. Screen 2 tests a darker gate (snow_inversion_s 45-60 W m-2) so the inversion stays at 64-70 N and fades
by 57-60 N.

Screen 2 (darker gate, s 45-60): d16n (16, cloud 0.9, s 60) obj 1.0054 S 0.9755; tails moved to the Atlantic-fed
coasts (bk_69n_20e Lapland, bk_69n_26w E Greenland) and W Siberia bk_60n_70e.
Screen 3 (+ e170 open-sea gate, model sea and ice): o16b (d16n + snow_inversion_open 0.5) obj 0.9965 S142 0.9755
(T -4.9 %); o16a (open 0.3) 0.9969; o20a 0.9994; o20c 1.0007. Remaining tails W Siberia bk_60n_70e 1.16,
u2_58n_95e 1.09 (already cold, -1 to -2 C). o16b -> gates.

## Sealed UU (B5 x12) FAILS: S 1.0080 (T +1.6 %), q05 0.941, q95 1.100. o16b NOT adopted; UU spent.
Split by sector: warm Canadian Arctic / central Siberia fixed (bk_66n_103w 5.99 -> 4.79, bk_64n_94w 4.86 -> 3.93,
bk_69n_91e 3.29 -> 1.99, bk_69n_76w 4.15 -> 3.51); already-cold Barents/Kara-side Russia and W Greenland worse
(bk_68n_57e 1.13 -> 2.36, bk_69n_49w 2.91 -> 4.98, bk_66n_45e 3.46 -> 4.41, bk_64n_74e 2.02 -> 2.42), the same as
bk_60n_70e / u2_58n_95e in the dev pool. Hypothesis: the Atlantic-water seas (Nordic, Barents) run 5-8 C cold and
freeze in the model, so e170 sees no open sea there and the inversion acts where real air stays maritime. The
inversion should be re-tried after a Nordic/Barents ocean-heat fix.

## Barents check (bk_68n_57e, January, r66)
Model SST -1.8 (frozen) everywhere; WOA +3..+5 in the west Barents (70-76 N), -1.5 in the east. Zonal sea To -5..-8.
The e26 subpolar current is keyed to coast side (self.side): slightly negative where WOA is warm (Atlantic inflow
from the open west edge), positive toward the Kara side. e171 (subpolar_current_lat1 80 or 84/12) changes nothing.
The Atlantic-water heat needs a world-legal inflow term (warm water entering from the open ocean upstream), not the
coast-side current: this is the r70 Nordic/Barents ocean-heat item. Retry e128+e157+e170 inversion (o16b) after it.

## e172 warm inflow from in-map geometry: not viable (code reverted, not committed)
Tried: up-wind/equatorward open-sea share x downstream land share. On bk_68n_57e (21-88 E at 73 N) the map's west edge
is already open Barents/Norwegian water and the off-map land share (chi_far) is a direction-free ~0.2, so every
Barents column looks equally open up-wind (0.67-0.82 west look, 0.42-0.71 east look): the box cannot see where the
Atlantic water enters. The inflow has to come from the off-map description (beyond_* / chi_far with direction),
which is the r70 off-map recalibration. Parked there, with the e128/e157/e170 inversion (o16b) to retry after.

## Nordic/Barents with a 2500 km margin (Norwegian Sea in-map), January, r66
Model freezes every sampled sea row north of ~50 N; WOA has 7-9 open (>0 C) sampled cells per row at 66-72 N (max
+6..+8). Pre-ice SST (To + currents) vs WOA: 66N 5-15E +0.4/+7.2, 70N 5E -0.9/+5.9, 70N 15E -1.5/+6.0, 74N 15E
-1.8/+3.2; Kara 74N 55E -1.8/-1.6 (right). The e26 subpolar term has the right sign (side -0.2..-0.36 = warm) and is
already saturated in latitude (e171 lat1 84/12 changes nothing), but its coast-side weight is small: doubling
subpolar_current (18) gives only +2.0..+2.6 C, still 3-5 C short, and would double the Labrador/Oyashio cooling.
The Nordic warmth is basin-scale ocean heat transport (the overturning), not a coast-side current: it needs its own
term at r70 (northward ocean heat into deep, open high-latitude basins), after which the o16b inversion is retried.
