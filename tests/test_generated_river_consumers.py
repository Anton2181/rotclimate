"""Generated-only tributaries must reach model consumers and their provenance."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from rotclimate.river_network import from_metadata, identity, irrigation, water_distance


def metadata():
    return dict(width=6, height=4, mi_per_px=1 / 1.609344, world={},
                rivers_sim=[[2.5, .5, 2.5, 3.5, 300.], [.5, 1.5, 2.5, 1.5, 20.]])


def test_generated_tributary_is_used_by_farming_and_transport(tmp_path, monkeypatch):
    import harvest.export as H
    import rotclimate.geography as G
    from polity.fields import navigable_rivers
    land = np.ones((4, 6), bool)
    # The reference raster deliberately contains no rivers at all.
    layers = dict(land=land, tier=np.ones(land.shape, int), lake=np.zeros_like(land), rivers=np.zeros_like(land))
    monkeypatch.setattr(G, 'source_layers', lambda: layers)
    monkeypatch.setattr(H, 'ROOT', tmp_path)
    (tmp_path / 'data/source').mkdir(parents=True)
    (tmp_path / 'data/source/elevation.png').write_bytes(b'fixture')
    (tmp_path / 'rotclimate').mkdir()
    (tmp_path / 'rotclimate/river_network.py').write_bytes(Path('rotclimate/river_network.py').read_bytes())
    meta = metadata()
    geo, key = H.geometry(meta, land.shape)
    assert geo['water_distance'][3, 2] == 0
    assert geo['water_distance'][3, 5] == pytest.approx(3)
    assert geo['irr'][0, 2] == 1
    assert navigable_rivers(land.shape, meta)[3, 2]
    changed = copy.deepcopy(meta)
    changed['rivers_sim'] = []
    other, other_key = H.geometry(changed, land.shape)
    assert other_key != key  # prevents reusing drawn/other-atlas geography caches
    assert not other['irr'].any() and np.isinf(other['water_distance']).all()


def test_diagonal_length_and_confluences_survive_aggregation():
    meta = dict(width=4, height=4, mi_per_px=1 / 1.609344,
                rivers_sim=[[.5, .5, 3.5, 3.5, 40.], [.5, .5, 3.5, 3.5, 40.]])
    native = from_metadata(meta)
    assert native.channels.sum() == 4
    assert native.length_km.sum() == pytest.approx(3 * np.sqrt(2))
    assert from_metadata(meta, (2, 2)).length_km.sum() == pytest.approx(native.length_km.sum())
    assert from_metadata(meta, (8, 8)).length_km.sum() == pytest.approx(native.length_km.sum())
    assert not native.large.any()


def test_missing_geometry_is_not_silently_replaced_by_drawing():
    meta = metadata()
    del meta['rivers_sim']
    with pytest.raises(ValueError, match='rivers_sim'):
        from_metadata(meta)
    meta['rivers_sim'] = []
    land = np.ones((4, 6), bool)
    assert np.isinf(water_distance(meta, land)).all()
    assert not irrigation(meta, land).any()
    lake = np.zeros_like(land); lake[2, 1] = True
    assert water_distance(meta, land, lake)[2, 1] == 0


def test_hand_uses_generated_channel_elevation():
    meta = metadata(); land = np.ones((4, 6), bool)
    z = np.zeros(land.shape); z[:, 4:] = 10
    plain = irrigation(meta, land)
    gated = irrigation(meta, land, z, hand_h0=5)
    assert gated[0, 4] == pytest.approx(plain[0, 4] * np.exp(-2))
    assert gated[0, 2] == 1


@pytest.mark.parametrize('segment', [
    [0, 0, 1, 1, 30], [.5, .5, 7.5, .5, 30], [.5, .5, 2.5, 1.5, 30],
    [.5, .5, .5, .5, 30], [.5, .5, 2.5, .5, -1],
])
def test_bad_generated_segments_fail_closed(segment):
    meta = metadata(); meta['rivers_sim'] = [segment]
    with pytest.raises(ValueError):
        from_metadata(meta)


def test_impossible_split_in_generated_drainage_is_rejected():
    meta = metadata()
    meta['rivers_sim'].append([2.5, 1.5, 3.5, 1.5, 20])
    with pytest.raises(ValueError, match='conflicting downstream'):
        from_metadata(meta)


def test_foraging_reads_generated_length_without_original_raster(monkeypatch, tmp_path):
    import rotclimate.geography as G
    import rotclimate.config as C
    import rotclimate.ebm as E
    from foraging.export import map_aquatic_inputs
    land = np.ones((4, 6), bool)
    monkeypatch.setattr(G, 'source_layers', lambda: dict(land=land, lake=np.zeros_like(land)))
    monkeypatch.setattr(C.Params, 'from_json', lambda p: SimpleNamespace(year_days=365, sst_offset=0))
    monkeypatch.setattr(E, 'ZonalClimate', lambda p: SimpleNamespace(ocean=lambda lat, day: np.zeros_like(lat)))
    meta = dict(metadata(), lat_center=0, km_per_deg=111, north_bearing=0)
    spec = dict(coast_scale_km=25, radius_km=1, map_river_scale=1, lake_weight=10)
    result = map_aquatic_inputs(tmp_path, meta, land.shape, land.shape, spec)
    assert result['river_index'][2, 2] > 0
    assert result['river_index'][2, 5] == pytest.approx(0, abs=1e-12)
    meta['rivers_sim'] = []
    assert not map_aquatic_inputs(tmp_path, meta, land.shape, land.shape, spec)['w_fresh'].any()


def test_provenance_changes_with_network_even_when_climate_is_identical():
    from harvest.export import physical_metadata
    meta = dict(metadata(), **{k:0 for k in ['km_per_deg', 'cell_px', 'lapse', 'lapse12', 'lat_center', 'north_bearing']}, arrays={})
    before = physical_metadata(meta)
    meta['rivers_sim'][0][-1] += 1
    assert physical_metadata(meta) != before
    assert identity(meta)['navigation_status'] == 'discharge_size_proxy_not_validated_navigability'


def test_missing_generated_cache_fails_and_explicit_empty_cache_is_valid():
    from rotclimate.river_network import metadata_from_cache
    with pytest.raises(ValueError, match='cache lacks generated rivers'):
        metadata_from_cache({})
    meta = metadata(); meta['rivers_sim'] = []
    assert metadata_from_cache({'river_network_json':np.array(json.dumps(meta))}) == meta


def test_corrected_renderers_reuse_the_published_network(monkeypatch):
    import rotclimate.atlas as A
    import rotclimate.render as R
    import rotclimate.river_network as N

    land = np.ones((4, 6), bool)
    for module in (A, R):
        monkeypatch.setattr(module, 'source_layers', lambda: {'land': land})
        monkeypatch.setattr(module, 'elevation_fullres', lambda *args: np.zeros(land.shape))
    monkeypatch.setattr(A, 'target_fullres', lambda: np.zeros(land.shape, int))

    def unexpected_routing(result):
        pytest.fail('A corrected render must use the published drainage geometry')

    monkeypatch.setattr(N, 'metadata_from_result', unexpected_routing)
    result = SimpleNamespace(grid=SimpleNamespace(land=land, f=1, pad=0),
                             params=SimpleNamespace(tier_tops=[100, 200, 300, 400], lapse_rate=6))
    published = metadata()
    full = R.FullRes(result, river_metadata=published)
    hires = A.HiRes(result, 2, river_metadata=full.river_metadata)

    assert full.river_metadata is hires.river_metadata is published
    np.testing.assert_array_equal(full.rivers, from_metadata(published).channels)
    assert hires.rivers[2:4, 4:6].any()


def test_dependent_maps_reject_old_or_changed_harvest_river_provenance(tmp_path):
    import hashlib
    import rotclimate.river_network as R
    meta = dict(metadata(), harvest={'fingerprint':'new-harvest'})
    with pytest.raises(ValueError, match='Rebuild Harvest'):
        R.require_harvest_network(tmp_path, meta)
    receipt = dict(fingerprint='new-harvest', geography={'river_network':identity(meta)},
                   inputs={'sources':{'rotclimate/river_network.py':hashlib.sha256(Path(R.__file__).read_bytes()).hexdigest()}})
    path = tmp_path / 'harvest_provenance.json'
    path.write_text(json.dumps(receipt))
    R.require_harvest_network(tmp_path, meta)
    meta['rivers_sim'] = []
    with pytest.raises(ValueError, match='Rebuild Harvest'):
        R.require_harvest_network(tmp_path, meta)
