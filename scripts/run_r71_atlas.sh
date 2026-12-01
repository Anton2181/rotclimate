#!/usr/bin/env bash
# r71 adopted 1 Dec 2026 (Earth part of the full joint recalibration): corrections for r71w, then the full release on the W7 world.
# Run after scripts/world_campaign_r71.py search and scripts/select_world_r71.py.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
TAG=r71 PARAMS=calibration/local_accuracy_20261023/r71w_params.json OUT=output/earth_correction_r71_20261201 \
  CAL=calibration/earth_correction_r71_20261201 bash scripts/retrain_earth_corrections.sh
bash scripts/release_r71.sh
