# The finalist penalty in climate calibration

The declared finalist score adds a penalty for the five largest regional regressions to the pooled temperature and rainfall score. The previous finalist emulator fitted regional responses only where a simulated candidate had exceeded 1.03. A region whose maximum was 1.029 could still belong among the five worst. The emulator could also fail to rank a set with no regions above 1.03.

The exact finalist, finalist emulator and v9 PPE ranking now share the same five-region calculation. Every scored region contributes a predicted response, and the final five are selected for each candidate. The fit uses deterministic initialization and the calibration knobs' declared units, including logarithmic knobs. The pooled score still uses the ratio of mean errors, independently of the regional penalty. PPE reports for older policies retain their declared ranking. The development, sentinel, sealed and transfer checks retain their established thresholds.

## Earth archive replay

Both methods ranked the same measured finalist in each ensemble. Among held-out candidates, both methods also selected the same measured best candidates and produced the same scores. The measured archive check covered 68 candidates and used each archive's original 97-region reference.

| Earth development archive | Candidates | Held-out candidates | Regions omitted by threshold in training | Held-out MAE, either method |
| --- | ---: | ---: | ---: | ---: |
| W21, ocean temperature | 36 | 9 | 19 | 0.00465 |
| W26, land albedo | 32 | 8 | 1 | 0.01024 |

The archived ensembles establish score parity there. A separate regression exercises a candidate with multiple losses between 1% and 3%. The expected score includes those losses when they fall among the five largest. The replay uses held-out parameter settings from development archives. A new r71 climate evaluation would require the original Earth development references and observation caches.

[Replay protocol](plan.json) · [Policy v9](../local_accuracy_20261023/policy_v9.json) · [Numeric replay](../../output/finalist_tail_20261204/replay.json)

## W45 readiness

The declared W45 design produced 40 Sobol samples and the r71 control. The runner now checks for every required paired reference summary before launching a candidate. In this checkout all nine summaries under the declared reference root **output/ppe_20261201/ref71** are missing. The run stopped before the first candidate and wrote no failed result rows. The fourth sealed bank was not drawn.

Three older r42 gate tests also need original reference fixtures under **output/desert_refit3_20261101/v3**, which are absent from this checkout.

[W45 plan](../ppe_20261123/plan_W45.json)

## Replay

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python scripts/replay_finalist_tail.py --out /path/to/replay.json
    python scripts/plot_finalist_tail.py --data /path/to/replay.json --out /path/to/finalist_tail_replay.png
