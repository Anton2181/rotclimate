"""Transfer the crop-capacity heartland pattern at the Earth test's 20 km scale."""

import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor
from scipy.sparse import csr_matrix
from scipy.stats import spearmanr

from harvest.models import core_term, lore_cores

ROOT = Path(__file__).resolve().parents[1]
BLIND = ROOT/'output/population_ledger_20261108/blind.json'
MODE = 'population_heartland_regions'
STEP_KM = 20.
EARTH_TRAVEL_STEP_KM = 3 * 111.32/12
BANDS = (
    (1., '#f2ecd9', 'Under 1'),
    (5., '#d9daab', '1 to under 5'),
    (15., '#b5c991', '5 to under 15'),
    (30., '#80aa80', '15 to under 30'),
    (60., '#528f7a', '30 to under 60'),
    (120., '#357170', '60 to under 120'),
    (np.inf, '#234a62', '120 or more'),
)
WATER = (214, 227, 240)


def overlaps(length_km, count):
    """Fractions of native cells that fall inside each output block."""
    starts = np.arange(0., length_km, STEP_KM)
    edges = np.r_[starts,length_km]
    native = np.linspace(0.,length_km,count+1)
    widths = np.minimum(edges[1:,None],native[None,1:])-np.maximum(edges[:-1,None],native[None,:-1])
    weights = csr_matrix(np.maximum(widths,0.)/np.diff(native))
    np.testing.assert_allclose(np.asarray(weights.sum(0)),1.,rtol=0,atol=2e-12)
    return weights, edges


def regions(meta, area, crop, cored, biome, elevation, budget):
    area = np.asarray(area,dtype=float)
    if area.ndim != 2 or any(field.shape != area.shape for field in (crop,cored,biome,elevation)):
        raise ValueError('Heartland population requires matching native grids')
    if not np.isfinite(budget) or budget <= 0 or not np.isfinite(area).all() or (area < 0).any():
        raise ValueError('Regional population requires finite area and a positive budget')
    land = area > 0
    for field in (crop,cored):
        if not np.isfinite(field[land]).all() or (field[land] < 0).any():
            raise ValueError('Heartland population weights must be finite and nonnegative')
    width_km = meta['width']*meta['mi_per_px']*1.609344
    height_km = meta['height']*meta['mi_per_px']*1.609344
    cell_km = width_km/area.shape[1]
    coarsen = max(1,round(EARTH_TRAVEL_STEP_KM/cell_km))
    if min(area.shape) < coarsen:
        raise ValueError('Atlas is smaller than the heartland travel grid')
    cores = lore_cores(meta['width'],meta['height'],area.shape)
    weights = core_term(land,biome,elevation,cell_km,cores,coarsen=coarsen)
    capacities = np.where(land,crop,0.) * area
    proposed = capacities * weights
    published = np.where(land,cored,0.) * area
    if proposed.sum() <= 0 or published.sum() <= 0:
        raise ValueError('Both heartland patterns need positive population weights')
    proposed *= budget/proposed.sum()
    published *= budget/published.sum()

    wx,x = overlaps(width_km,area.shape[1])
    wy,y = overlaps(height_km,area.shape[0])

    def rollup(field):
        blocks = wy @ (wx @ field.T).T
        np.testing.assert_allclose(blocks.sum(),field.sum(),rtol=2e-12)
        return blocks

    land_area = rollup(area)
    revised_people = rollup(proposed)
    existing_people = rollup(published)
    valid = land_area > 0
    density = np.divide(revised_people,land_area,out=np.zeros_like(land_area),where=valid)
    existing_density = np.divide(existing_people,land_area,out=np.zeros_like(land_area),where=valid)
    rho = spearmanr(density[valid],existing_density[valid]).statistic if np.count_nonzero(valid) > 1 else np.nan
    stats = dict(
        blocks=int(valid.sum()), land_km2=float(land_area.sum()), budget=float(budget),
        travel_step_km=coarsen*cell_km, block_km=STEP_KM,
        existing_pattern_rank_correlation=float(rho) if np.isfinite(rho) else None,
        redistributed_share=float(np.abs(revised_people-existing_people).sum()/(2*budget)),
        native_cells_over_annual_crop_capacity=int(np.count_nonzero(proposed > capacities + 1e-8)),
    )
    return x,y,land_area,revised_people,existing_people,density,existing_density,stats


def regional_layer(folder, meta, area, harvest, climate, budget):
    from rotclimate.geography import source_layers

    x,y,land,people,existing,density,baseline,stats = regions(
        meta,area,harvest['crop_capacity'],harvest['settlement_cored'],climate['biome'],climate['elev'],budget,
    )
    footprint = source_layers()['land']
    if footprint.shape != (meta['height'],meta['width']):
        raise ValueError('Regional population requires the matching source-map coastline')
    px = meta['mi_per_px']*1.609344
    bx = np.searchsorted(x,(np.arange(meta['width'])+.5)*px,side='right')-1
    by = np.searchsorted(y,(np.arange(meta['height'])+.5)*px,side='right')-1
    bounds = [upper for upper,_,_ in BANDS[:-1]]
    colors = np.array([ImageColor.getrgb(color) for _,color,_ in BANDS],dtype='uint8')
    rgb = colors[np.searchsorted(bounds,density[np.ix_(by,bx)],side='right')]
    rgb[~footprint] = WATER
    Image.fromarray(rgb).save(folder/f'{MODE}.webp',lossless=True)
    with (folder/f'{MODE}.csv').open('w',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['row','column','east_from_left_km','south_from_top_km','width_km','height_km','land_km2',
                         'heartland_people','existing_heartland_people','heartland_people_per_land_km2',
                         'existing_heartland_people_per_land_km2'])
        for row,col in zip(*np.nonzero(land)):
            writer.writerow([row,col,x[col],y[row],x[col+1]-x[col],y[row+1]-y[row],land[row,col],
                             people[row,col],existing[row,col],density[row,col],baseline[row,col]])

    raw = BLIND.read_bytes()
    blocks = json.loads(raw)['blocks']['20km']
    rho = blocks['P2_cored']['spearman']
    stats['earth_benchmark_sha256'] = hashlib.sha256(raw).hexdigest()
    layer = dict(
        id=MODE,label='Regional heartland density',kind='categories',group='Population',controls=[],
        file=f'{MODE}.webp',download=f'{MODE}.csv',comparison=stats,
        items=[dict(color=color,label=label) for _,color,label in BANDS],
        note=(f'People per land km² in 20 × 20 km blocks. Crop capacity is weighted by travel from the lore heartlands. '
              f'This model structure ranked Domesday densities at {rho:.2f} across {blocks["n_blocks"]} held-out '
              f'20 km blocks. The atlas allocates its supplied central endemic budget of {budget:,.0f} people. '
              'The CSV compares this with the existing heartland map at the same budget and scale. Map-edge blocks can be smaller.'),
    )
    return layer
