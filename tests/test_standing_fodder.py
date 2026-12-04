import numpy as np

from harvest.standing_fodder import winter_feed


def run(growth, access, cut):
    return winter_feed(np.asarray(growth, float), np.full(12, 5.), np.asarray(access, float),
                       cut_fraction=cut, hay_capacity=110., standing_retention=.96, annual_hay_loss=.1)


def test_cut_hay_service_is_independent_of_snow_when_no_surplus_is_left_standing():
    growth = np.r_[120., np.zeros(11)]
    open_ = run(growth, np.ones(12), 1.)
    covered = run(growth, np.zeros(12), 1.)
    np.testing.assert_allclose(open_.hay, covered.hay)
    np.testing.assert_allclose(covered.unmet, 0.)
    assert np.all(covered.standing == 0.)


def test_covered_standing_forage_can_be_grazed_when_the_snow_recedes():
    growth = np.r_[120., np.zeros(11)]
    access = np.r_[1., np.zeros(5), np.ones(6)]
    result = run(growth, access, 0.)
    np.testing.assert_array_equal(result.standing[1:6], 0.)
    assert result.standing[6] > 0.
    np.testing.assert_allclose(result.standing_start, result.standing_end, atol=1e-8)
    np.testing.assert_allclose(result.fresh + result.standing + result.hay + result.unmet, 5.)


def test_only_the_uncut_surplus_enters_the_standing_reserve():
    growth = np.r_[120., np.zeros(11)]
    result = run(growth, np.ones(12), .5)
    np.testing.assert_allclose(result.standing.sum() + result.weathered, 57.5, atol=1e-8)
    np.testing.assert_allclose(result.hay.sum() + result.hay_lost + result.hay_overflow, 57.5, atol=1e-8)
