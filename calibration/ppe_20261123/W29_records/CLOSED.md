# W29 — Earth part of the r65 big recalibration: CLOSED, not adopted

Joint refit of 12 continental settings on r64c (wave 1 73 points, wave 2 12 emulator points).

- Development score (S55): best w2_010 0.9872, w2_008 0.9883 (r64c = 1.0000). The emulator's prediction (0.987) held.
- M3 finalist (obj = S97 + 0.25 x mean of top-5 excesses, must be < 1): **every point fails**.
  Best w2_008 1.0024, w2_011 1.0025, w2_004/003 1.0039; w2_010 1.0146; w1_038 1.0298.
- The regions that get worse are always the same: u2_58n_95e (central Siberia, Krasnoyarsk, up to x1.26), bc_coast (x1.07-1.23),
  kazakh_steppe (x1.08-1.18), u3_4n_29e, southern_italy.
- What every winner does: land_offset colder (-2.05..-2.24 vs -1.75), land_coupling_insolation lower (1.2-1.3 vs 1.71),
  continental_mean lower (5.5-6.0 vs 6.5), wet_cooling lower (0.31-0.36 vs 0.43), snow_inversion on (2.9-5.8) with
  snow_inversion_cloud ~0.8-1.0. Net land T bias -0.02.
  The world-average land warm bias is real, but cooling the land everywhere makes central Siberia's already too-cold spring colder.
- Conclusion: the remaining gain is blocked by the west-east cold-interior dipole (findings in calibration/wetcool_20261128/findings.md).
  Changing land parameters alone cannot get past it. The fix needed is circulation: spring warm advection reaching central Siberia.
  Two waves used; closed per policy. r65 stays reserved; r64c stays the reference.
