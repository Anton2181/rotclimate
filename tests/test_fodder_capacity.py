import numpy as np
from scipy.optimize import linprog

from harvest.fodder_capacity import maximum_monthly_feed
from harvest.food_stocks import periodic_food_year


def test_storage_cap_limits_a_single_annual_harvest_over_the_other_eleven_months():
    supply = np.r_[120., np.zeros(11)]
    assert maximum_monthly_feed(supply, 0, annual_loss=0.) == 0
    assert maximum_monthly_feed(supply, 55, annual_loss=0.) == 5
    assert maximum_monthly_feed(supply, 110, annual_loss=0.) == 10


def test_maximum_feed_matches_an_independent_periodic_linear_program():
    rng = np.random.default_rng(42)
    for loss in (0., .1, .6):
        retention = (1 - loss) ** (1 / 12)
        for capacity in (0., 20., 60.):
            for distribution in (np.arange(12.), rng.exponential(5, 12)):
                actual = maximum_monthly_feed(distribution, capacity, annual_loss=loss)
                constraints = np.zeros((12, 13))
                bins = np.arange(12)
                constraints[:, 0] = 1
                constraints[bins, bins + 1] = -1
                constraints[bins, np.roll(bins, -1) + 1] = 1 / retention
                solution = linprog(np.r_[-1., np.zeros(12)], A_ub=constraints, b_ub=distribution,
                                   bounds=[(0, None)] + [(0, capacity * retention)] * 12)
                assert solution.success
                np.testing.assert_allclose(actual, solution.x[0], atol=2e-10)
                repeating = periodic_food_year(distribution, np.full(12, actual), capacity,
                                                loss_fraction_year=loss, step_days=365/12, record=True)
                assert repeating.unmet < 1e-8
