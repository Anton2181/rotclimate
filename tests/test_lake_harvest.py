"""Verify overlapping lake budgets and unsupported water cells."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_lake_harvest import lake_footprint


def test_fish_source_counts_once_when_multiple_land_pixels_reach_it():
    land = np.zeros((5, 6), bool)
    lake = np.zeros_like(land)
    land[0, 0] = land[0, 2] = True
    lake[0, 1] = lake[1, 0] = lake[4, 5] = True
    received, allocated = lake_footprint(land, lake, cell_km=1., radius_km=1.)
    np.testing.assert_allclose(received[land], [1.5, .5])
    np.testing.assert_allclose(received.sum(), 2.)
    assert not allocated[4, 5]
    assert allocated.sum() == 2
    assert not received[~land].any()


def test_water_beyond_map_edge_does_not_wrap_to_other_side():
    land = np.zeros((4, 5), bool)
    lake = np.zeros_like(land)
    land[0, -1] = True
    lake[0, 0] = True
    received, allocated = lake_footprint(land, lake, cell_km=1., radius_km=1.)
    assert not allocated.any()
    assert not received.any()
