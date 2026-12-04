"""Exercise the shared-endpoint and year-seam requirements."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_seasonal_town_contact import contact_counts


def test_seasonal_window_counts_common_peers_across_year_seam():
    costs = np.full((12, 5, 5), np.inf)
    costs[:, 0, 1] = costs[:, 1, 0] = 1.
    costs[[11, 0], 0, 2] = costs[[11, 0], 2, 0] = 2.
    # These two peers near town zero occur in different months.
    costs[11, 0, 3] = costs[11, 3, 0] = 2.
    costs[0, 0, 4] = costs[0, 4, 0] = 2.
    counts = contact_counts(costs, [1., 2.])
    np.testing.assert_array_equal(counts["year_round"][:, 0], [1, 1])
    np.testing.assert_array_equal(counts["best_two_months"][:, 0], [1, 2])
    np.testing.assert_array_equal(counts["seasonal_gain"][:, 0], [0, 1])
    np.testing.assert_array_equal(counts["first_best_window_start"][:, 0], [1, 12])
