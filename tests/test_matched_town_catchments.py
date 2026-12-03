import numpy as np

from scripts.match_northern_town_catchments import assign_pairs


def test_matches_maximum_eligible_towns_before_minimizing_distances():
    features = {"x": np.array([3., 1., 2., 4.5])}
    north = np.array([True, True, False, False])
    a, b, candidates = assign_pairs(features, north, {"x": 1.5})
    np.testing.assert_array_equal(a, [0, 1])
    np.testing.assert_array_equal(b, [3, 2])
    np.testing.assert_array_equal(candidates, [2, 1])


def test_roster_category_cannot_be_traded_for_a_closer_match():
    features = {"x": np.array([0., .1, 1.])}
    north = np.array([True, False, False])
    marked = np.array([False, True, False])
    _, control, candidates = assign_pairs(features, north, {"x": 2.}, marked)
    np.testing.assert_array_equal(control, [2])
    np.testing.assert_array_equal(candidates, [1])
