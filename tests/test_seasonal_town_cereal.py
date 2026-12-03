import numpy as np

from scripts.stage_seasonal_town_cereal import local_arrivals, minimum_zero_loss_capacity, run_year, town_arrivals


def test_season_weighted_freight_keeps_harvest_timing_and_delays_imports_across_year_end():
    owners = np.array([[0, 0, 1], [0, -1, 1]])
    delivery_share = np.array([[1., .5, 1.], [.5, 0., 1.]])
    grain = np.array([120., 40., 24.])
    harvest_month = np.array([11, 5, 4])
    local = local_arrivals(owners, delivery_share, grain, harvest_month, towns=2)
    expected = np.zeros((12, 2))
    expected[11, 0], expected[5, 0], expected[4, 1] = 90., 10., 24.
    np.testing.assert_allclose(local, expected)

    shipments = np.array([[0., 1., 40., 30.]])
    arrivals, exported, imported = town_arrivals(local, np.array([100., 24.]), shipments)
    expected[11, 0], expected[5, 0] = 54., 6.
    expected[0, 1], expected[6, 1] = 27., 3.
    np.testing.assert_allclose(arrivals, expected)
    np.testing.assert_allclose(arrivals.sum(), local.sum() - exported.sum() + imported.sum())

    need = np.array([60., 48.])
    monthly_need = np.broadcast_to(need / 12, arrivals.shape)
    # The receiver needs enough stored cereal to bridge bins 5–11, with 3 units arriving in bin 6.
    np.testing.assert_allclose(minimum_zero_loss_capacity(arrivals, monthly_need), [49., 25.])
    small, large = (run_year(arrivals, need, days) for days in (90, 365))
    assert np.all(large["consumed_kcal"] > small["consumed_kcal"])
