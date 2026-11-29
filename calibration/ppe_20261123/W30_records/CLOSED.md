# W30 CLOSED: no adoption (r64d stands)

Plan: West African rain-belt timing (e134 itcz_land_lag_days, e136 itcz_land_sharp)
+ e132 cold-current fade + W20 rain knobs, fitted against r64d. Two waves (49 + 12), the most allowed.

Best: w2_011. Its broad score was good (S97 0.9871, P +0.2%), but the finalist
objective came out 1.0267, failing the M3 gate (obj < 1). Its worst boxes:
t_13n_7w 1.183, s3_10n_13e 1.179, s2_7n_23e 1.173.
The best wave-1 point, w1_047, scored 1.0421.

Finding: with a lag above about 30 days, the rain belt's northern-edge boxes (Mali, Chad/Cameroon,
CAR) get worse in every configuration tried, while the Gulf of Guinea and Sudan improve.
The problem is structural: the land ITCZ position/width does not depend on surface moisture, so
the north edge overshoots once the timing is delayed. The next attempt needs a mechanism
(e.g. a north-edge rain cutoff tied to the land moisture or dryness index), not a refit.
Emulator: S55 LOO RMSE 0.00075, corr 0.998. Top sensitivities: rh_threshold 0.39,
itcz_land_lag_days 0.18, inflow_sst 0.12.
