"""Reassemble the published fantasy inputs used for town placement, tracks and local collection.

Mirrors polity.fields.compute and scripts/prepare_settlement_feedback.py without
rerunning climate. Callers verify exact reproduction of published towns/owners.
"""
import copy, json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from harvest.export import climate_arrays, geometry
from harvest.models import core_term, lore_cores
from population.export import decode_harvest
from polity import fields as F, control as C, seasons as S, network as N
from rotclimate.geography import target_fullres

DATA = ROOT / 'atlases/earth_fit/data'


def world(mode, data=None):
    data = DATA if data is None else Path(data)
    original = json.loads((data / 'atlas.json').read_text()); meta = copy.deepcopy(original)
    folder = data / ('corrected' if mode == 'corrected' else '')
    if mode == 'corrected':
        for k in ('arrays', 'lapse12', 'cell_px', 'harvest'):
            meta[k] = original['corrected_climate'][k]
    arrays = climate_arrays(folder, meta); elev = np.asarray(arrays['elev'], float); shape = elev.shape
    geo, _ = geometry(meta, shape); land = geo['land_fraction'] > .5
    cell = meta['width'] / shape[1] * meta['mi_per_px'] * 1.609344
    hm, hf = decode_harvest(folder, meta)
    density = np.where(land, hf['settlement_base'] * hm['occupation']['scenarios']['central'], 0.)
    route = F.block_any(F.rgba('roads.png')[..., 3] > 0, shape); road = route & land
    ferry = ndi.binary_closing(route, iterations=2) & ~land
    towns = F.settlements(shape); _, nearest = ndi.distance_transform_edt(~land, return_indices=True)
    marked = [(int(nearest[0, t['row'], t['col']]), int(nearest[1, t['row'], t['col']])) for t in towns]
    ids, info = F.polity_fills(shape)
    named = land & np.isin(ids, [i for i, record in info.items() if record['name']])
    biome = np.asarray(arrays['biome'])
    swamp = np.asarray(Image.fromarray((target_fullres() == 5).astype(np.uint8) * 255).resize((shape[1], shape[0]), Image.Resampling.BOX)) > 127
    prior = core_term(land, biome, elev, cell, lore_cores(meta['width'], meta['height'], shape))
    from polity.forest_travel import enabled, map_forest          # forest in travel (C2), as polity/administrative_world.py
    forest = map_forest(data, original, mode, shape) if enabled() else None
    return dict(mode=mode, data=data, folder=folder, meta=meta, arrays=arrays, shape=shape, land=land, elev=elev, cell=cell, density=density,
        road=road, ferry=ferry, marked=marked, claim_ids=ids, claim_info=info, claimed=land & (ids > 0),
        named_claims=named, biome=biome, swamp=swamp,
        land_fraction=geo['land_fraction'], harvest=hf, water_km=geo['water_distance'], aridity=hf['aridity'],
        dry_water_km=F.map_dry_water_km(), prior=prior, forest=forest)


def collection_owner(w, nodes, base_bin, max_days):
    """One-day foot-collection partition (zero-based owner, -1 unassigned), as the reviewed ledger inputs."""
    return collection_paths(w, nodes, base_bin, max_days)[0]


def collection_paths(w, nodes, base_bin, max_days, seasonal=False):
    """Partition, and optionally check the same foot paths in all twelve months."""
    shape = w['shape']; size = shape[0] * shape[1]; land = w['land']
    climate = F.map_climate(w.get('data', DATA), w['meta'], w['arrays'], shape)
    wd = dict(elev=w['elev'], land=land, road=w['road'], density=w['density'], cell_km=w['cell'], biome=w['biome'],
              swamp=w['swamp'], tilt=w['meta']['world']['tilt'], river=F.navigable_rivers(shape, w['meta']), **climate)
    if w.get('forest') is not None: wd['forest'] = w['forest']
    st = N.statics(wd); cl = N.climate(wd, st)
    def graph(month):
        crossing = np.where(st['basin'] > 0, S.CROSS_DAYS * (1 + S.FLOOD_GAIN * S.flood_index(cl['flow'][month][st['basin']])), 0.)
        a, b, d = C.foot_edges(w['elev'], land, w['road'], S.month_terrain(st['eta'], cl, month), w['cell'],
            np.full(shape, C.OFF_PATH), road_factor=1 + (S.MUD_ROAD - 1) * cl['mud'][month], cross=crossing)
        return csr_matrix((d, (a, b)), shape=(size, size))
    base = graph(base_bin)
    nodes = np.asarray(nodes, int)
    days, parent, roots = dijkstra(base.T.tocsr(), indices=nodes, min_only=True, return_predecessors=True, directed=True)
    valid = land.ravel() & np.isfinite(days) & (days <= max_days)
    lookup = np.full(size, -1, int); lookup[nodes] = np.arange(len(nodes))
    owner = np.full(size, -1, int); owner[valid] = lookup[roots[valid]]
    if not seasonal:
        return owner, None
    from polity.sustained_presence import fixed_path_days
    parent[nodes] = nodes
    local = np.flatnonzero(valid)
    order = local[parent[local] != local]
    order = order[np.argsort(days[order])]
    access = []
    for month in range(12):
        outward, inward = fixed_path_days(base if month == base_bin else graph(month), parent, order)
        access.append((outward[local] <= max_days) & (inward[local] <= max_days))
    return owner, np.stack(access)


def tracks(w, suggested):
    from polity.control import path_factor, terrain_coefficient, travel_graph
    from polity.settle import minor_roads
    bare = travel_graph(w['elev'], w['land'], w['road'], terrain_coefficient(w['biome'], w['swamp'], None, w.get('forest')), w['cell'],
                        path_factor(w['density']), w['ferry'])
    mask, routes, links = minor_roads(bare, w['shape'], w['road'], suggested, w['marked'])
    return mask
