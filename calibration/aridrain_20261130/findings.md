# e181 / e181b arid large-scale rain cut — NEGATIVE (30 Nov 2026, base r69)
e181 cuts the large-scale (dynamics x RH gate) rain over land where the model's own one-year rain < arid_rain_mm.
Alone (a5/a9/b9/c9): finalist 1.091-1.422; strips the real frontal rain of cold dry lands (Mongolia bk_46n_93e 1.5-3.2,
Verkhoyansk, Yakutia, Iran plateau). e181b adds a hot-air gate (arid_rain_hot_c 24/27): finalist h5 1.0016, k9 1.0017,
h9 1.0040; neutral overall.
Key result: even a 90 % cut of the hot-desert large-scale rate removes only a quarter of the Saharan rain (u_21n_21e
76 -> 57 mm/yr, obs 2; Sudan s3_17n_34e 160 -> 152, obs 74): the rain is SUPPLY-limited. With a lower rate the column
holds more water until the same convergence rains out. Rain-rate and sub-cloud gates (e178, e178b, e181, e181b) cannot
fix the Sahel/Sahara excess; the moisture convergence into the Sahara (monsoon inflow reach / heat-low convergence of
moisture) must change. Not adopted; code default off.

# e182 desert vent (column moisture sink over hot deserts) — NEGATIVE but the right lever (30 Nov 2026)
desert_vent 0.3 / 1 / 3 per day (arid_rain_mm 300, hot gate 24 C): finalist 1.0273 / 1.0600 / 1.1046.
It does remove the Saharan excess (u_21n_21e 76 -> 19 -> 5 mm/yr, obs 2; Sudan s3_17n_34e 160 -> 89 -> 34, obs 74),
confirming supply control. But it strips real hot-season rain elsewhere: W Australian desert u_24s_124e 1.29-1.63
(monsoon storms), algeria_sahara 1.10-1.20, Mongolia bk_46n_93e 1.06-1.48 (summer), Najd drier still (84 -> 54, obs
123). The Saharan Air Layer export is specific to the African/Arabian easterly-jet setting; a world-legal
discriminator is still needed (candidate: desert fetch upstream in the easterlies, or the shallow heat-low depth).
Not adopted; code default off.

# e182b wide-desert gate — NEGATIVE (30 Nov 2026)
desert_vent_share 0.4/0.6 at 1500 km: no effect (Sahara 76 mm unchanged): on the 56 km regional maps the 1500 km
hot-desert share peaks at 0.56 in the central Sahara. At 700 km (in-map mean / max): Sahara 0.39/0.71, Sudan 0.27/0.87,
Najd 0.34/0.60 (targets) vs W Australia 0.31/0.57, Algeria 0.59/0.71, Mongolia 0.06/0.11 (to spare). No threshold
separates them: desert extent is not the discriminator. The Sahel/Sahara excess stays open (circulation: how far the
monsoon inflow carries moisture; W30 history).
