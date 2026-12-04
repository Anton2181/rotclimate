# W45 neutral control

W45's first point, **w1_base**, sets the subpolar heat amplitude to zero. It checks that the original campaign design, the portable r71 reference, the local WorldClim and NOAA inputs, and the benchmark code form a consistent paired comparison before any candidate is scored.

The runner can process an explicit number of pending points with a chosen worker count. It resumes in design order and freezes the parameters for each point before reusing completed parts. Each new benchmark part records its process output in **benchmark.log**. Failures with a newly written, failed numerical certificate enter the ledger as unsuccessful candidates. A setup error or interruption leaves the point pending with its log available for diagnosis.

The audit checks the ledger against the actual regional packets, including matching forcing receipts. It compares each regional temperature and rain error, calculates the pooled and finalist scores, and checks the hashes of the exported cell data. Matching scores and cell packets qualify the neutral comparison. They do not measure the effect of adjusting subpolar ocean heat.

## Reproduction

Use the initialized [W45 design with the rebuilt reference](../forcing_receipts_20261204/W45_rebuilt_reference.json) and the [pinned Earth inputs](../forcing_receipts_20261204/README.md).

    .venv/bin/python -I scripts/ppe.py run calibration/forcing_receipts_20261204/W45_rebuilt_reference.json --limit 1 --workers 2
    .venv/bin/python -I scripts/audit_w45_control.py --out output/w45_neutral_control_20261204/control.json

On a fresh run directory, initialize the original design with the runner's **design** command before attempting the first point. With one completed point in the ledger, the same bounded run command advances to the first Sobol candidate.
