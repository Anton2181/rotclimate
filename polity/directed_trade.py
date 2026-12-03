"""Directed trade contracts, with historical functions preserved separately.

The existing travel graph has asymmetric river, slope and wind costs. A
hinterland bringing goods to town uses cell -> town costs. Gravity shipments
are ordered pairs, with independent costs and routes in each direction.
The cost scale and population weights remain declared scenarios, not an
identified model of ancient town sizes.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from .trade import COST_SCALE, _depth


def _towns(net, towns):
    towns = np.asarray(towns, dtype=np.int64)
    if (towns.ndim != 1 or len(np.unique(towns)) != len(towns) or
            (towns < 0).any() or (towns >= net.n_cells).any()):
        raise ValueError('Need unique towns on physical cells')
    return towns


def inbound_catchments(net, towns, people):
    """Assign each cell to the town it can reach most cheaply.

    Returns people per town and town-array owner indices (-1 unreachable).
    Auxiliary river nodes route goods but do not hold a separate population.
    """
    towns = _towns(net, towns)
    people = np.asarray(people, dtype=float).ravel()
    if len(people) != net.n_cells or not np.isfinite(people).all() or (people < 0).any():
        raise ValueError('Need finite nonnegative population per physical cell')
    if not len(towns):
        return np.zeros(0), np.full(net.n_cells, -1, dtype=np.int64)
    # Deterministic tie-breaking uses physical node IDs, independent of the
    # order in which town records happen to be listed.
    _, _, roots = dijkstra(net.base.T.tocsr(), directed=True, indices=np.sort(towns),
                           min_only=True, return_predecessors=True)
    lookup = {int(t): i for i, t in enumerate(towns)}
    owner = np.array([lookup.get(int(t), -1) for t in roots[:net.n_cells]])
    reached = owner >= 0
    mass = np.bincount(owner[reached], weights=people[reached], minlength=len(towns))
    return mass, owner


def gravity_routes(nets, towns, mass, scale=COST_SCALE, sources=300, limit_scale=6., progress=None, checkpoint_dir=None):
    """Mean ordered gravity shipments per directed edge (from, to, volume).

    A pair is retained if at least one endpoint is among the largest `sources`
    towns. Both directions of that pair are evaluated once. Smaller-to-smaller
    trade is omitted explicitly. Volumes P_i P_j exp(-c_ij/scale) are relative
    gravity weights, not tonnes, market equilibrium or conserved grain stocks.
    Paths beyond limit_scale * scale are excluded, as in the legacy model.
    """
    if not len(nets):
        raise ValueError('Need at least one seasonal network')
    towns = _towns(nets[0], towns)
    mass = np.asarray(mass, dtype=float)
    if (mass.shape != towns.shape or not np.isfinite(mass).all() or (mass < 0).any() or
            not np.isfinite(scale) or scale <= 0 or not np.isfinite(limit_scale) or limit_scale <= 0 or
            not isinstance(sources, int) or isinstance(sources, bool) or sources < 1):
        raise ValueError('Invalid directed gravity inputs')
    shape = nets[0].base.shape
    # Seasonal networks may have different auxiliary river nodes. Aggregate
    # directed physical edges only when node topology is actually the same.
    if any(net.base.shape != shape or net.n_cells != nets[0].n_cells for net in nets):
        raise ValueError('Directed route aggregation requires matching node topology')
    if shape[0]>nets[0].n_cells:
        mapping=getattr(nets[0],'river_cells',None)
        if mapping is None or any(not np.array_equal(getattr(net,'river_cells',None),mapping) for net in nets):
            raise ValueError('Auxiliary river-node identities differ between seasons')
    top = np.lexsort((towns, -mass))[:sources]
    selected = np.zeros(len(towns), dtype=bool)
    selected[top] = True
    accumulated = csr_matrix(shape, dtype=float)
    from . import checkpoints
    checkpoint = checkpoints.slot(checkpoint_dir, 'gravity', nets, [towns, mass],
        dict(scale=float(scale), sources=sources, limit_scale=float(limit_scale)))
    saved = checkpoints.read(checkpoint)
    completed_season, completed_market = 0, 0
    if saved is not None:
        completed_season, completed_market = int(saved['season']), int(saved['market'])
        if (tuple(saved['shape']) != shape or not 0 <= completed_season <= len(nets)
                or not 0 <= completed_market <= len(top)):
            raise ValueError('Invalid gravity checkpoint')
        accumulated = csr_matrix((saved['data'], saved['indices'], saved['indptr']), shape=shape)
        if not np.isfinite(accumulated.data).all() or (accumulated.data < 0).any():
            raise ValueError('Invalid cached gravity traffic')
    def save(season, market):
        checkpoints.write(checkpoint, season=season, market=market, shape=np.array(shape),
            data=accumulated.data, indices=accumulated.indices, indptr=accumulated.indptr)
    for season,net in enumerate(nets,1):
        if season <= completed_season: continue
        reverse_graph = None
        for ordinal,i in enumerate(top,1):
            if season == completed_season + 1 and ordinal <= completed_market: continue
            for reverse in (False, True):
                keep = (~selected if reverse else np.ones(len(towns), dtype=bool)).copy()
                keep[i] = False
                if not keep.any() or mass[i]==0:
                    continue
                if reverse and reverse_graph is None:
                    reverse_graph = net.base.T.tocsr()
                graph = reverse_graph if reverse else net.base
                costs, parent = dijkstra(graph, directed=True, indices=int(towns[i]),
                                          limit=scale*limit_scale, return_predecessors=True)
                values = mass[i]*mass*np.exp(-costs[towns]/scale)
                values[~keep] = 0.
                traffic = np.zeros(shape[0])
                np.add.at(traffic, towns, values)
                live = np.flatnonzero((parent >= 0) & np.isfinite(costs))
                if not len(live) or not values.any():
                    continue
                depth = _depth(parent)
                order = live[np.argsort(-depth[live], kind='stable')]
                cuts = np.flatnonzero(np.diff(depth[order])) + 1
                for group in np.split(order, cuts):
                    np.add.at(traffic, parent[group], traffic[group])
                nodes = live[traffic[live] > 0]
                origin, destination = (nodes, parent[nodes]) if reverse else (parent[nodes], nodes)
                accumulated += csr_matrix((traffic[nodes], (origin, destination)), shape=shape)
            if progress is not None and (ordinal%25==0 or ordinal==len(top)):
                progress(f'Freight season {season}/{len(nets)}: market {ordinal}/{len(top)}')
            if ordinal%25==0 or ordinal==len(top):
                save(season - 1, ordinal)
        save(season, 0)
    out = (accumulated/len(nets)).tocoo()
    return out.row, out.col, out.data


def map_fields(r, scale=COST_SCALE, sources=300, outward_access=None, progress=None, checkpoint_dir=None,
               *, all_land=False):
    """Directed trade fields with the same geography and population scenario.

    Existing outward market-access indicators retain their direction and are
    not used to predict town sizes. A publication-only refresh can reuse those
    indicators when the graph inputs and eligible population are unchanged.
    """
    from . import trade as T
    width=r['land'].shape[1]
    towns=np.array([t['row']*width+t['col'] for t in r['towns']],dtype=np.int64)
    eligible = r['land'] if all_land else r['land'] & (r['claim'] >= 0)
    people=np.where(eligible,r['density'],0.)*r['cell_km']**2
    nets=[T.cost_network(r['world'],r['statics'],r['climate'],m,r['ports'],r['river_places']) for m in T.TRADE_MONTHS]
    mass,owner=inbound_catchments(nets[2],towns,people)
    if outward_access is None:
        ma=T.market_access(nets,towns,people,[T.LOCAL_SCALE,scale],checkpoint_dir=checkpoint_dir)
    else:
        ma=np.asarray(outward_access,dtype=float)
        if ma.shape!=(2,len(towns)) or not np.isfinite(ma).all() or (ma<0).any():
            raise ValueError('Invalid unchanged outward-access indicators')
    if progress:progress('Inbound catchments prepared; routing ordered shipments')
    origin,destination,volume=gravity_routes(nets,towns,mass,scale,sources,progress=progress,checkpoint_dir=checkpoint_dir)
    n=nets[0].n_cells
    node_cell=np.arange(nets[0].base.shape[0])
    river=getattr(nets[0],'river_cells',np.zeros(0,dtype=np.int64))
    node_cell[n:n+len(river)]=river
    node_cell[node_cell>=n]=-1
    a,b=node_cell[origin],node_cell[destination]
    ok=(a>=0)&(b>=0)&(a!=b)
    through=np.zeros(n)
    np.maximum.at(through,a[ok],volume[ok]);np.maximum.at(through,b[ok],volume[ok])
    return dict(towns=towns,mass=mass,catchment=owner.reshape(r['land'].shape),ma_local=ma[0],ma=ma[1],
                edges=(a[ok],b[ok],volume[ok]),through=through.reshape(r['land'].shape),area_ha=None,
                scale=scale,model='inbound-directed',market_access_direction='outbound',
                eligible_people=float(people.sum()),unassigned_people=float(people.ravel()[owner<0].sum()))
