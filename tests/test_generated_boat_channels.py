import numpy as np
from scipy.sparse.csgraph import connected_components

from polity import administrative_hierarchy, freight_corridors, network, trade, transport
from polity.fields import generated_river_fields


def example_world():
    land = np.ones((3, 3), bool)
    meta = dict(width=6, height=6, mi_per_px=1 / 1.609344,
                rivers_sim=[
                    [.5, .5, 5.5, .5, 300.],
                    [5.5, 1.5, .5, 1.5, 300.],
                    [2.5, 2.5, 2.5, 1.5, 199.],
                ])
    monthly = np.ones((12, *land.shape))
    world = dict(land=land, elev=np.zeros(land.shape), cell_km=2,
                 density=np.ones(land.shape), biome=np.zeros(land.shape, int),
                 lat=np.zeros(land.shape), road=np.zeros_like(land),
                 T=18 * monthly, Tmax=22 * monthly, Tmin=14 * monthly, P=60 * monthly,
                 u=3 * monthly, v=0 * monthly, sigma=2 * monthly, wind=4 * monthly,
                 **generated_river_fields(land.shape, meta))
    return world


def test_same_bank_cells_do_not_join_or_reverse_generated_channels():
    world = example_world()
    st = network.statics(world)
    channels = st["boat_channels"]
    np.testing.assert_array_equal(channels.native_cells, np.arange(12))
    np.testing.assert_array_equal(channels.bank_cells, [0, 0, 1, 1, 2, 2] * 2)
    np.testing.assert_array_equal(channels.native_cells[channels.origins], [0, 1, 2, 3, 4, 7, 8, 9, 10, 11])
    np.testing.assert_array_equal(channels.native_cells[channels.receivers], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    flow = np.ones(st["n_basins"] + 1)
    src, dst, days, _ = network.river_legs(st, flow, world["cell_km"])
    offset = world["land"].size
    expected = len(channels.origins)
    np.testing.assert_array_equal(src[:expected] - offset, channels.origins)
    np.testing.assert_array_equal(dst[:expected] - offset, channels.receivers)
    np.testing.assert_allclose(days[:expected], 1 / transport.RIVER_DOWN_KM_DAY)
    np.testing.assert_allclose(days[expected:], 1 / transport.RIVER_UP_KM_DAY)
    low = network.river_legs(st, flow * .2, world["cell_km"])
    np.testing.assert_array_equal(low[0], src[:expected])
    np.testing.assert_array_equal(low[1], dst[:expected])
    np.testing.assert_allclose(low[2], days[:expected] * 2)


def test_each_route_builder_keeps_the_two_boat_channels_separate():
    world = example_world()
    st = network.statics(world)
    climate = network.climate(world, st)
    climate["flow"][:] = 1.
    places = [(0, 0), (0, 0)]
    people = network.month_network(world, st, climate, 0, river_places=places, sea=False)
    markets = trade.cost_network(world, st, climate, 0, river_places=places)
    freight = freight_corridors.month_freight_network(world, st, climate, 0, river_places=places)
    administration, _ = administrative_hierarchy.month_graph(world, st, climate, 0, (), places)
    for graph in (people.base, markets.base, freight.base, administration):
        boats = graph[9:21, 9:21]
        assert connected_components(boats, directed=False, return_labels=False) == 2
        assert boats.nnz == 20
        # Both boat nodes that share this bank retain access to it.
        assert graph[0, 9] > 0 and graph[0, 15] > 0
        assert graph[9, 0] > 0 and graph[15, 0] > 0
    assert people.base[0, 9] == transport.RIVER_BOARD_DAYS
    assert freight.paths(0, [2])[2].travel_days > 0


def test_legacy_masks_keep_their_original_boat_legs():
    world = example_world()
    del world["generated_rivers"]
    st = network.statics(world)
    flow = np.ones(st["n_basins"] + 1)
    expected = transport.river_edges(st["basin"], st["steps"], flow, 2, world["land"].size)
    for old, actual in zip(expected, network.river_legs(st, flow, 2)):
        np.testing.assert_array_equal(old, actual)


def test_channels_with_no_land_connection_make_no_boat_edges():
    world = example_world()
    world["land"][0, 1] = False
    st = network.statics(world)
    assert set(st["river_cells"]) == {0, 2}
    for value, orientation in zip(network.river_legs(st, np.ones(st["n_basins"] + 1), 2)[:2],
                                  (st["boat_channels"].origins, st["boat_channels"].receivers)):
        assert len(value) == 2 * len(orientation)
    for origin, receiver in zip(st["boat_channels"].origins, st["boat_channels"].receivers):
        assert st["river_cells"][origin] == st["river_cells"][receiver]
    np.testing.assert_allclose(st["boat_channels"].length_km, 1.)
