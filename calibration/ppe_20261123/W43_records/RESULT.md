# W43 (hot-dry joint refit: e153 + e194 + e195 + clear-sky longwave + dry_heating vs r71): FAIL, r71 stands

49 points, 0 failed; every design point worse than r71. Emulator LOO rmse 0.0008, corr 0.9988; sensitivity sparse_evap
0.25, cloud_longwave 0.24, sparse_evap_mm 0.20, lw_ref_rh 0.11, dry_heating_hot 0.08, dry_heating 0.08, desert_albedo 0.05.
Emulated finalist optimum 1.0025 with e153, e194 and e195 all ~0 (r71's own longwave and dry_heating values).
Conclusion: the three new terms do not help jointly either. The cold hot-dry group (Najd, Sudan, Deccan, N India, Iran)
needs heat that the warm group (E Sahara, Tibesti, Zambia/Tanzania, Altiplano) does not; no surface-energy, albedo or
evaporation term in the model separates them. Leads not yet built: the cold group's radiative deficit (it gets colder
when drier) points at the column water / downward longwave over moist-monsoon-margin land, i.e. the column water itself
(NCEP PW is higher there than the model's in the dry season: N India 10-18 vs 13-26 mm).
