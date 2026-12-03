import numpy as np

from polity.control import foot_edges
from scripts.stage_footpath_pace_sensitivity import mean_cost_paces


def test_uniform_and_half_pace_match_the_full_reference_walking_cost():
    land = np.ones((2, 3), bool)
    world = dict(land=land, road=np.zeros_like(land), cell_km=5.,
                 elev=np.array([[0., 0., 100.], [0., 600., 100.]]))
    st = dict(eta=np.array([[1., 1., 1.], [1.5, 1.5, 1.]]),
              paths=np.array([[.6, .9, .8], [.7, .85, .95]]))
    variants, summary = mean_cost_paces(world, st)
    for choices in (st["paths"], *variants.values()):
        _, _, prices = foot_edges(world["elev"], land, world["road"], st["eta"], world["cell_km"], paths=choices)
        np.testing.assert_allclose(prices.mean(), summary["full_contrast_mean_days_per_edge"], rtol=2e-13)
    assert np.ptp(variants["uniform"]) == 0
    assert 0 < np.ptp(variants["half"]) < np.ptp(st["paths"])
