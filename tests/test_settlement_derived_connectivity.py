import numpy as np

from scripts.stage_settlement_derived_connectivity import settlement_tracks


def test_town_tracks_follow_reversible_near_neighbors_on_land():
    land = np.array([[True, True, True, False, True, True, True]])
    world = dict(land=land, elev=np.zeros(land.shape), road=np.zeros_like(land), cell_km=16.)
    st = dict(eta=np.ones(land.shape), paths=np.full(land.shape, .6), basin=np.zeros(land.shape, int))
    coords = [(0, x) for x in (0, 1, 2, 4, 6)]
    tracks, receipt = settlement_tracks(dict(world=world, statics=st), coords)
    np.testing.assert_array_equal(tracks, land)
    assert receipt == dict(links=3, unique_track_cells=6, summed_link_length_km=64.)
