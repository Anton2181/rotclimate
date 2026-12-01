# W42 (hot-dry / rain-reach joint refit vs r71): FAIL, r71 stands

Knobs onset_base, onset_base_descent (NEW e135c), onset_gap_deg, descent_warming, dry_heating, subsidence_warming,
convective_rh_heat. 49 points, 0 failed; best design obj 0.9992 (w1_021, report estimate). Emulator LOO rmse 0.0002,
corr 0.9998; sensitivity dry_heating 0.43, convective_rh_heat 0.26, descent_warming 0.10, onset_gap 0.08,
subsidence_warming 0.08, e135c 0.02-0.02. Emulated finalist optimum 1.0018 at r71's own energy values (dry_heating 1.5,
subsidence 6.5, convective_rh_heat 0.39) with a weak cap (onset_base 0.2-0.3): nothing beats r71.
Conclusion: r71's hot-dry energy terms are at their joint optimum; the 1.7-2.3 C cold bias of hot dry land is not a
knob problem in this family (as W27 found on r64b). It needs a structural term: e.g. clear-sky longwave of dry desert
air (low column water) or the boundary layer's sensible heating depth, scored on the arid + tropical_dry regimes.
