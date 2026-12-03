import numpy as np

from scripts.earth_northern_mobility import analogue_frequencies, label
from scripts.stage_earth_climate_analogue_coverage import mean_land


def test_relocated_villages_are_not_counted_as_seasonally_mobile():
    assert label(6, 0, 3) == 0
    assert label(5, 0, 3) == 1
    assert label(0, 6, 5) == 2
    assert label(0, 7, 4) == 3


def test_analogue_frequencies_normalize_and_keep_rare_outcomes_distinct_from_zero():
    p, distance = analogue_frequencies(np.zeros((24, 4)), np.ones(24, int), np.zeros((2, 4)))
    np.testing.assert_array_equal(distance, [0., 0.])
    np.testing.assert_allclose(p, np.tile(np.array([.5, 24.5, .5, .5]) / 26, (2, 1)))


def test_tied_reference_cases_share_the_last_neighbor_slot():
    features = np.r_[np.zeros((23, 4)), [[1., 0., 0., 0.], [-1., 0., 0., 0.]]]
    labels = np.r_[np.zeros(23, int), [1, 2]]
    probabilities, _ = analogue_frequencies(features, labels, np.zeros((1, 4)))
    reversed_, _ = analogue_frequencies(features[::-1], labels[::-1], np.zeros((1, 4)))
    np.testing.assert_allclose(probabilities, reversed_, atol=1e-12)
    np.testing.assert_allclose(probabilities[0, 1], probabilities[0, 2], atol=1e-12)


def test_coastal_smoothing_uses_only_land_values():
    from scipy import ndimage as ndi

    land = np.array([[True, False], [True, False]])
    weights = ndi.uniform_filter(land.astype(float), size=5, mode="constant")
    np.testing.assert_allclose(mean_land(np.array([[2., np.nan], [4., 999.]]), land, weights), 3.)
