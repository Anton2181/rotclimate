import numpy as np

from scripts.stage_year_round_town_link_time import BUDGETS, trip_metrics, update_cost


def test_repeated_trips_require_the_same_destination_each_month_and_slower_leg():
    month1 = update_cost(None, np.arange(4), np.array([0., 2., np.inf, 2.]), np.array([0., 3., 1., 2.]))
    month2 = update_cost(month1, np.arange(4), np.array([0., 4., 1., 2.]), np.array([0., 1., 1., np.inf]))
    np.testing.assert_array_equal(month2[0], [0, 1])
    np.testing.assert_array_equal(month2[1], [0., 4.])


def test_nth_neighbor_counts_distinct_towns_without_counting_its_own_residents_as_a_peer():
    nodes = np.array([0, 1, 2, 3])
    others = [(np.array([i]), np.array([0.])) for i in nodes[1:]]
    costs = [(np.arange(5), np.array([0., 3., 5., 4., 2.])), *others]
    results = trip_metrics(costs, nodes, np.array([10., 20., 30., 40., 50.]), np.ones(5))
    i = np.flatnonzero(BUDGETS == 4)[0]
    assert results["towns"][i, 0] == 2
    assert results["people"][i, 0] == 120
    np.testing.assert_array_equal(results["nth_days"][:, 0], [3., 5., np.inf])
