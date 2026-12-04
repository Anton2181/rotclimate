# W45 neutral control

W45's first point, **w1_base**, sets the subpolar heat amplitude to zero. It checks that the original campaign design, the portable r71 reference, the local WorldClim and NOAA inputs, and the benchmark code form a consistent paired comparison before any candidate is scored.

The runner can process an explicit number of pending points with a chosen worker count. It resumes in design order and freezes the parameters for each point before reusing completed parts. Each new benchmark part records its process output in **benchmark.log**. Failures with a newly written, failed numerical certificate enter the ledger as unsuccessful candidates. A setup error or interruption leaves the point pending with its log available for diagnosis.

The audit checks the ledger against the actual regional packets, including matching forcing receipts. It compares each regional temperature and rain error, calculates the pooled and finalist scores, and checks the hashes of the exported cell data. Matching scores and cell packets qualify the neutral comparison. The refit candidates supply the separate test of changing subpolar ocean heat.

## Verified control

All 142 development regions reproduced the r71 reference's temperature MAE, rain loss and exported cell packet exactly. The pooled score and finalist score both equal 1.0000. The first fixed Sobol point follows the neutral control in the same design and result ledger.

[Control receipt](../../output/w45_neutral_control_20261204/control.json) · [First-candidate protocol](first_candidate_plan.json)

## First fixed Sobol point

Point **w1_000** passed the regional numerical and pairing checks. Its pooled score is **1.00023**, with a 90% interval of **0.99936–1.00126**, and its finalist score is **1.00433**. Both scores use lower values for better performance. It missed the development gate.

| Region | Temperature MAE, reference → candidate | Rain loss, reference → candidate | Change in combined regional error |
| --- | ---: | ---: | ---: |
| Iceland | 4.950 → 4.883°C | 1.02831 → 1.02803 | −0.70% |
| Kolyma coast | 4.619 → 4.619°C | 0.25614 → 0.25614 | 0.00% |
| SE Greenland | 2.090 → 2.329°C | 1.26459 → 1.26702 | +5.80% |
| Nova Scotia | 1.677 → 1.769°C | 0.31063 → 0.30827 | +2.34% |

Nine of the 142 regional composite scores changed. The evidence records all regional errors and the five contributions to the finalist penalty. This run measures the first of 40 refit candidates. The experiment retains its original wave and regional guard rules.

[First-candidate receipt](../../output/w45_neutral_control_20261204/first_candidate.json) · [Measured checkpoint ledger](../../output/w45_neutral_control_20261204/checkpoint_results.jsonl)

## Reproduction

Use the initialized [W45 design with the rebuilt reference](../forcing_receipts_20261204/W45_rebuilt_reference.json) and the [pinned Earth inputs](../forcing_receipts_20261204/README.md).

    .venv/bin/python -I scripts/ppe.py run calibration/forcing_receipts_20261204/W45_rebuilt_reference.json --limit 1 --workers 2
    .venv/bin/python -I scripts/audit_w45_control.py --out output/w45_neutral_control_20261204/control.json
    .venv/bin/python -I scripts/ppe.py run calibration/forcing_receipts_20261204/W45_rebuilt_reference.json --limit 1 --workers 2
    .venv/bin/python -I scripts/report_w45_checkpoint.py --out output/w45_neutral_control_20261204

On a fresh run directory, initialize the original design with the runner's **design** command before attempting the first point. With one completed point in the ledger, the same bounded run command advances to the first Sobol candidate.
