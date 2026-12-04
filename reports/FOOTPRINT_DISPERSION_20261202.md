# City footprint uncertainty across four Roman regions

2 December 2026. All eight model and region comparisons selected the existing
spread. The candidate therefore reproduces both original prediction ensembles
and falls below the declared 1% predictive-score improvement threshold.

The [settlement calibration page](../atlases/earth_evidence/settlement_calibration/index.html#footprint-evidence)
now shows where the model's 80% footprint ranges cover the observations. It
also shows how far regional area totals diverge even when pooled coverage
looks reasonable.

| Held-out records | Count | Within the 80% range | Median upper-to-lower bound ratio | Generated area ÷ observed |
| --- | ---: | ---: | ---: | ---: |
| All AD 200 compatible | 663 | 82% | 21.0× | 1.33× |
| Inhabited-area subset | 152 | 85% | 20.3× | 1.38× |
| Southwest, inhabited area | 23 | 95.7% | 17.0× | 1.19× |
| Southeast, inhabited area | 32 | 62.5% | 12.7× | 0.47× |
| Northwest, inhabited area | 80 | 91% | 23.1× | 2.19× |
| Northeast, inhabited area | 17 | 82% | 20.2× | 2.24× |

These are the predictions from the existing hinterland population feature.
Pooled log-area CRPS is 0.6067 and 0.5938 for the broad and inhabited-area
cohorts. The intercept-only model scores 0.6200 and 0.6120. In the northeastern
inhabited-area subset, the population feature scores 0.7658 against 0.6814 for
the intercept, a 12.38% loss. The very wide ranges and the contrasting total
biases call for dated regional footprint evidence before adding city ranges to
the fantasy map.

## Design and verification

The [protocol](../calibration/roman_benchmark_20261117/footprint_dispersion.json)
was committed in `c71baa26b` before scoring. The nine multipliers span 0.5 to
2 times the original inner residual RMS. The selection objective averages
log-area CRPS equally across the three inner test regions. Both mean models
use the same 256 paired simulation seeds, area bounds, four contiguous outer
test regions and 120 km projected separation buffer. Outer outcomes are used
only for evaluation.

The original measurement-pilot packet supplies the 664 full-precision areas.
The archived Roman table supplies the occupation and measurement-basis flags.
The runner verifies their hashes and joins, reconstructs all 32 spatial masks,
replays both reference ensembles exactly, verifies that eight outer outcome
perturbations leave training unchanged, and checks 2,656 individual scores
with the direct pairwise CRPS formula. The source data were used in earlier
studies. The test conditions on known sites, and the catalogue areas lack
measured-phase dates.

A fresh run reproduces the score table, receipt, ensembles and figure byte for
byte. Chromium checks the evidence map, regional values, layout and downloads
at desktop width and at mobile width in both light and dark modes.

```sh
.venv/bin/python -I scripts/footprint_dispersion.py --evidence-root /path/to/evidence-checkout --out /tmp/footprint-dispersion-replay
.venv/bin/python -I scripts/publish_settlement_calibration.py --footprint-only
```

The publisher reads the study receipt, verifies the figure and CSV, and
refreshes the settlement evidence page and its three release hashes.
The atlas continues to use the existing footprint model.
