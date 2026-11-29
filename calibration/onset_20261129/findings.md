# e135 onset cap on top of W30 best point (w2_011): parked

Scored against r64d. P = the rain-error change against r64d. The box columns are each box's score ratio against r64d.

| variant | S97 | P | Mali t_13n_7w | s3_10n_13e | s2_7n_23e | N Australia s_17s_137e | tropical_wet |
|---|---|---|---|---|---|---|---|
| ob3 (0.3) | 0.9880 | +0.3% | 1.151 | 1.145 | ~1.24 | 1.300 | 1.024 |
| ob6 (0.6) | 0.9905 | +0.7% | - | - | 1.333 | 1.467 | 1.034 |
| ob9 (0.9) | 0.9943 | +1.4% | - | - | 1.441 | 1.601 | 1.051 |

The cap trims Mali's early rain a little, but its |lat| < 22 gate also caps the southern-hemisphere
monsoon onset (N Australia, southern Amazon), which the e134 land lag already makes late. No variant
can clear the finalist gate (it needs every box no worse than about 1.1).

Diagnosis carried forward: the e134 land lag, applied to both hemispheres, is the common harm. NH West Africa
wants a ~30-40 d lag (the Gulf of Guinea fix e132 plus a late jump). The SH monsoons (Australia, the Amazon) want
their onset no later than r64d's. Next mechanism to try: tie the land lag to the moisture source (a dry desert
poleward of the belt: Sahara yes, Australia/Amazon no), not a hemisphere switch. Until then the West Africa
gains (Nigeria T 3.1 -> 0.9 C, Sudan, Chad) stay unadopted. r64d stands.

## Follow-up: NH-only e134 lag (temporary env-gated diagnostic, now removed)
w2_011 with the e134 lag applied north of the equator only: S97 0.9874, P +0.2%, tropical_wet 1.018.
N Australia s_17s_137e was still 1.157. The north-edge boxes were unchanged: t_13n_7w 1.183, s3_10n_13e 1.197,
s2_7n_23e 1.174, sahel_niger 1.124. **The hemisphere hypothesis is refuted.** The SH harm does not come from the land lag
(it comes from the shared rain knobs: rh_threshold / inflow). The north-edge excess is in the shoulder months, not the belt position.
Next lead: West Africa's shoulder-season (Apr-May, Sep-Oct) rain at 10-14 N is about twice the observed amount at every belt timing.
Look at the moisture inflow (inflow_gain / inflow_sst) reaching the north edge before and after the belt, not at the timing.
