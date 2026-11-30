# e180 gateway heat h20 — sealed XX FAIL (uninformative), not adopted (30 Nov 2026)
h20 (r68 + gateway_heat 20, gateway_lat0 64): finalist 0.9871 (S142 0.9865, T -1.4 %, P -1.3 %; worst bk_67n_176w 1.010),
dev6 0.9865 PASS, fine28 1.0002 PASS, sentinel 0.9984 PASS. N Norway bk_69n_20e: sea frozen Jan-Apr under r68 (base To
-10 C, currents +2.4); e180 weight 0.66 there, 0 on E Greenland, Iceland, Labrador, Okhotsk, Gulf of Alaska.
Sealed XX declared B5,B3 x12, but the 5 B5 boxes left are Antarctic (excluded by policy v9), so all 12 came from B3
(25-40 deg) where e180 is inactive: S 1.0000, q05 1.0000 -> FAIL by rule (q05 < 1 needed). Not adopted.
Lesson: bank_draw skipped excluded boxes; the bank has NO unspent scored box poleward of 48 deg. A new high-latitude
bank (declared before use) is needed before any boreal/Arctic change can be sealed-tested. h20 stays a component for
the r70 joint recalibration. lat0 55 versions (g6/g10/g14) failed on Western Europe (North Sea heat -> rain +19 %).

## Retest on the new high-latitude bank: sealed YY FAIL (30 Nov 2026)
Owner chose a new high-latitude reserve and one retest. calibration/sealed_bank_hl_20261130 (seed 20261130, 64 boxes:
H1 9, H2 25, H3 30), YY = H2,H3 x12. h20 vs r68: S 1.112, T +7.2 %, P +15.2 %, q05 0.986, q95 1.359 -> FAIL.
All from one box: hl_71n_54e (Novaya Zemlya) T MAE 2.73 -> 6.04 C, rain loss 0.35 -> 1.16; the other 11 are 0.89-1.00
(Yukon hl_63n_130w 0.89). Novaya Zemlya lies on the eastern side of the pole-open Barents, so e180 heats it fully;
on Earth the Atlantic water cools and sinks eastward and that sea freezes in winter. NOT ADOPTED; r68 stands.
A next version would decay the heat along the inflow path from the basin's equatorward entrance (distance from open
sea equatorward), not by east-side x pole-openness alone: r70 item.

## After r69: gateway_lat0 60/58 (Iceland) — NEGATIVE (30 Nov 2026)
Iceland bk_64n_19w: model sea -1.5 C all year (WOA +5..+9.5), rain 244 vs 1192 mm; SE/E Greenland 177/1163, 140/906.
Lowering gateway_lat0 to 60/58 (and 60 at 30 K): finalist 1.0361 / 1.0672 / 1.0493. Iceland unchanged (an island with
land on both sides is not an "eastern basin side"); W Europe rain 1021 -> 1199-1349 (obs 875), British Isles wetter, and
N Norway worse (the entrance moved). The subpolar North Atlantic as a whole (the Irminger/North Atlantic Current, AMOC
heat) is too cold; needs a basin-scale overturning term, not the east-side gateway. r70 item.

## e183 offshore subpolar heat — NEGATIVE (30 Nov 2026, base r69)
subpolar_heat 4/8/12 (open sea > 200 km offshore, pole-open, 52-72 deg, fading from a 58 deg entrance): finalist
1.0161 / 1.0467 / 1.0886. Iceland rain barely moves (244 -> 251/259/267, obs 1191) though its air warms (-4.7 -> -3.4
C); SE Greenland 176 -> 212 (obs 1162); British Isles 1154 -> 1268-1555 (obs 1082), W Europe 1021 -> 1090-1239 (obs
875). The Iceland/Greenland rain deficit is NOT sea-moisture limited: it is the storm/orographic rain on steep coasts
(model dyn and rh at Iceland moderate, Ws 5-15 mm). Next lead: orographic lift from the storm-track wind on steep
coasts (e34 subgrid_orographic / e3 crest cap) at high latitude. Not adopted; code default off.

## orographic_gust_ms (existing opt-in, never screened) — NEGATIVE (30 Nov 2026, base r69)
2 / 4 / 7 m/s: S142 0.9990 / 0.9968 / 0.9937 but finalist 1.0027 / 1.0053 / 1.0132 (dry interior mountains wetter:
bk_46n_93e, r_40n_94e, great_basin). The stormy steep coasts barely move: Iceland 244 -> 259 (obs 1191), SE Greenland
176 -> 233 (1162), BC 737 -> 751 (1281). Neither sea warmth (e183) nor storm gust lift fills the high-latitude coastal
rain deficit: the moisture supply reaching these coasts (column 5-15 mm, model low-level onshore flow) needs a wind /
PW comparison with reanalysis before the next mechanism.
