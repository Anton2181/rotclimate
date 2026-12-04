"""Verify equally distant lake analogues share the last neighbor slots."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from earth_satellite_lake_ice import brier, find_analogues


def test_tied_analogues_share_cutoff_slots():
    features = np.r_[np.zeros(10), np.ones(4)].reshape(-1, 1)
    observed = np.eye(3)[np.r_[np.zeros(10, int), 1, 1, 2, 2]]
    for order in (np.arange(14), np.arange(13, -1, -1)):
        predicted, distance = find_analogues(features[order], observed[order], [[0.]])
        np.testing.assert_allclose(predicted, [[10 / 12, 1 / 12, 1 / 12]])
        np.testing.assert_allclose(distance, [1.])


def test_multiclass_error_includes_within_lake_variation():
    predicted = np.array([[.4, .4, .2]])
    observed = np.array([[.5, 0., .5]])
    actual = np.mean(np.square(predicted - np.eye(3)[[0, 2]]).sum(1))
    np.testing.assert_allclose(brier(predicted, observed), [actual])
