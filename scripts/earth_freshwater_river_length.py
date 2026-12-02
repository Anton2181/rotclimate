"""Transfer-test the foraging river-length convention on four Earth islands."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.path import Path as Polygon
import numpy as np
from PIL import Image
import shapefile
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from binford_aquatic_inputs import EARTH_KM, river_points
from prepare_population_extension import ETOPO, body, decode_etopo_grid
from rotclimate import routing

PLAN = ROOT/'calibration/forager_binford_20261031/generated_river_length_transfer.json'
WORLDCLIM = 'https://geodata.ucdavis.edu/climate/worldclim/2_1/base/'
NATURAL_EARTH = 'https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_rivers_lake_centerlines.zip'
LAND = 'https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_land.zip'
SECONDS_PER_YEAR = 365 * 86400


def source(cache, name, url, maximum):
    path = cache/name
    if path.exists():
        raw = path.read_bytes()
    else:
        raw = body(url, maximum)
        with NamedTemporaryFile(dir=cache, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
        temporary.replace(path)
    return raw, dict(url=url, cache=name, sha256=hashlib.sha256(raw).hexdigest())


def elevation(island, cache):
    start, stop = [round((v + 90) * 60) for v in island['lat']]
    left, right = [round((v + 180) * 60) for v in island['lon']]
    pieces, provenance = [], []
    for lo in range(start, stop, 120):
        hi = min(lo + 120, stop)
        url = ETOPO + f'?z[{lo}:1:{hi-1}][{left}:1:{right-1}]'
        raw, receipt = source(cache, f"{island['id']}_{lo}_{hi}.dods", url, 2 * 1024**2)
        z, lat, lon = decode_etopo_grid(raw, hi-lo, right-left)
        np.testing.assert_allclose(lat, -90 + (np.arange(lo, hi) + .5)/60, rtol=0, atol=1e-8)
        np.testing.assert_allclose(lon, -180 + (np.arange(left, right) + .5)/60, rtol=0, atol=1e-8)
        pieces.append(z)
        provenance.append(receipt)
    return np.concatenate(pieces).astype(float), provenance


def project(lat, lon, anchor):
    lat, lon = np.radians(lat), np.radians(lon)
    lat0, lon0 = np.radians(anchor)
    delta = lon - lon0
    east = np.cos(lat) * np.sin(delta)
    north = np.cos(lat0) * np.sin(lat) - np.sin(lat0) * np.cos(lat) * np.cos(delta)
    sin_c = np.hypot(east, north)
    cos_c = np.sin(lat0) * np.sin(lat) + np.cos(lat0) * np.cos(lat) * np.cos(delta)
    scale = EARTH_KM * np.divide(np.arctan2(sin_c, cos_c), sin_c, out=np.ones_like(sin_c), where=sin_c > 0)
    return scale * east, scale * north


def inverse(x, y, anchor):
    lat0, lon0 = np.radians(anchor)
    c = np.hypot(x, y)/EARTH_KM
    s = np.sinc(c/np.pi)/EARTH_KM
    lat = np.arcsin(np.cos(c)*np.sin(lat0) + y*s*np.cos(lat0))
    lon = lon0 + np.arctan2(x*s, np.cos(c)*np.cos(lat0) - y*s*np.sin(lat0))
    return np.degrees(lat), np.degrees(lon)


def island_polygon(reader, anchor):
    lat, lon = anchor
    polygons = []
    for shape in reader.iterShapes():
        west, south, east, north = shape.bbox
        if not (west <= lon <= east and south <= lat <= north):
            continue
        for start, stop in zip(shape.parts, [*shape.parts[1:], len(shape.points)]):
            ring = Polygon(shape.points[start:stop])
            if ring.contains_point((lon,lat)):
                polygons.append(ring)
    if len(polygons) != 1:
        raise ValueError(f'Expected one land polygon at {anchor}, found {len(polygons)}')
    return polygons[0]


def grid(island, z, spacing, radius, coastline):
    # Include the projected envelope of all four source-window edges.
    south, north = island['lat']
    west, east = island['lon']
    lat = np.r_[np.linspace(south,north,101),np.linspace(south,north,101),np.full(101,south),np.full(101,north)]
    lon = np.r_[np.full(101,west),np.full(101,east),np.linspace(west,east,101),np.linspace(west,east,101)]
    bx, by = project(lat, lon, island['anchor'])
    axes = [np.arange(np.floor(v.min()/spacing), np.ceil(v.max()/spacing)+1) * spacing for v in (bx, by)]
    x, y = np.meshgrid(*axes)
    lat, lon = inverse(x, y, island['anchor'])
    terrain = ndi.map_coordinates(z, [(lat-south)*60-.5, (lon-west)*60-.5], order=1, mode='constant', cval=-1)
    positive = terrain > 0
    mask = np.zeros(positive.shape, bool)
    mask[positive] = coastline.contains_points(np.column_stack((lon[positive],lat[positive])))
    labels, _ = ndi.label(mask, np.ones((3,3), bool))
    anchor = (abs(axes[1]).argmin(), abs(axes[0]).argmin())
    code = labels[anchor]
    if code == 0:
        raise ValueError(f"{island['name']} anchor is off land")
    land = labels == code
    border = np.ceil(radius/spacing).astype(int)
    if (land[:border].any() or land[-border:].any()
            or land[:,:border].any() or land[:,-border:].any()):
        raise ValueError(f"{island['name']} does not fit inside the window with the declared buffer")
    return x, y, terrain, land, lat, lon


def monthly(archive, variable, lat, lon):
    cells_per_degree = 6
    rr = (90 - lat)*cells_per_degree - .5
    cc = (lon + 180)*cells_per_degree - .5
    top, bottom = int(np.floor(rr.min()))-3, int(np.ceil(rr.max()))+4
    left, right = int(np.floor(cc.min()))-3, int(np.ceil(cc.max()))+4
    fields = []
    for month in range(1,13):
        member = f'wc2.1_10m_{variable}_{month:02d}.tif'
        with Image.open(io.BytesIO(archive.read(member))) as image:
            if image.size != (2160,1080):
                raise ValueError(f'Unexpected WorldClim raster shape for {member}')
            values = np.asarray(image.crop((left,top,right,bottom)), dtype=float)
        valid = np.isfinite(values) & (values >= (-100 if variable == 'tavg' else 0))
        if not valid.any():
            raise ValueError(f'WorldClim has no valid data near {member}')
        if not valid.all():
            _, nearest = ndi.distance_transform_edt(~valid, return_indices=True)
            values = values[tuple(nearest)]
        fields.append(ndi.map_coordinates(values, [rr-top,cc-left], order=1, mode='nearest'))
    return np.array(fields)


def draw_segments(x, y, receiver, discharge, cutoff):
    cells = np.flatnonzero((receiver >= 0) & (discharge > cutoff))
    xy = np.column_stack((x.ravel(),y.ravel()))
    return np.stack((xy[cells], xy[receiver[cells]]), axis=1)


def edge_samples(segments, step):
    points, weights = [], []
    for start, end in segments:
        length = np.linalg.norm(end - start)
        count = int(np.ceil(length/step))
        u = (np.arange(count) + .5)/count
        points.extend(start + u[:,None]*(end-start))
        weights.extend(np.full(count, length/count))
    return np.array(points).reshape(-1,2), np.array(weights)


def neighborhoods(centres, points, weights, radius):
    tree = cKDTree(points)
    inside = tree.query_ball_point(centres, radius)
    return np.array([weights[np.asarray(indices, int)].sum() for indices in inside]) * 100/(np.pi*radius**2)


def sample_island(island, settings, cache, climate, reference, coastline):
    spacing = settings['spacing_km']
    radius = settings['radius_km']
    z, provenance = elevation(island, cache)
    x, y, terrain, land, lat, lon = grid(island, z, spacing, radius, coastline)
    t = monthly(climate['tavg'], 'tavg', lat[land], lon[land])
    p = monthly(climate['prec'], 'prec', lat[land], lon[land])
    annual_runoff = routing.runoff_from_months(t, p, 365/12)
    source = np.zeros(land.size)
    source[land.ravel()] = annual_runoff/1000 * (spacing*1000)**2 / SECONDS_PER_YEAR
    receiver, order = routing._flood(terrain, land, routing.NB)
    routed = routing._accumulate(order, receiver, source)
    if len(order) != land.sum():
        raise ValueError('Priority-Flood missed some of the island')
    np.testing.assert_allclose(routed[land.ravel() & (receiver < 0)].sum(), source.sum(), rtol=2e-13)
    segments = draw_segments(x, y, receiver, routed, settings['discharge_above_m3_s'])
    points, weights = edge_samples(segments, settings['reference_step_km'])
    np.testing.assert_allclose(weights.sum(), np.linalg.norm(segments[:,1]-segments[:,0],axis=1).sum(), rtol=2e-13)

    ref_latlon, ref_weight = reference
    south,north = island['lat']
    west,east = island['lon']
    within = ((ref_latlon[:,0]>=south) & (ref_latlon[:,0]<=north)
              & (ref_latlon[:,1]>=west) & (ref_latlon[:,1]<=east))
    reference_points_in_polygon = int(coastline.contains_points(ref_latlon[within][:,::-1]).sum())
    rx, ry = project(*ref_latlon[within].T, island['anchor'])
    qx, qy = (rx-x[0,0])/spacing, (ry-y[0,0])/spacing
    keep = ndi.map_coordinates(land, [qy,qx], order=0, mode='constant', cval=0)
    refs = np.column_stack((rx[keep],ry[keep]))
    ref_weight = ref_weight[within][keep]

    sx = settings['sample_spacing_km']
    lattice = np.meshgrid(
        np.arange(np.ceil(x.min()/sx),1+np.floor(x.max()/sx))*sx,
        np.arange(np.ceil(y.min()/sx),1+np.floor(y.max()/sx))*sx,
    )
    centres = np.column_stack([v.ravel() for v in lattice])
    ic = (centres-np.array([x[0,0],y[0,0]]))/spacing
    centres = centres[ndi.map_coordinates(land, ic[:,::-1].T, order=0, mode='constant', cval=0)]
    if not centres.size:
        raise ValueError('The comparison lattice has no land cells')
    a = neighborhoods(centres, points, weights, radius)
    b = neighborhoods(centres, refs, ref_weight, radius)
    return dict(island=island, land=land, x=x, y=y, segments=segments, refs=refs,
                centres=centres, routed=a, reference=b, sources=provenance,
                source_q_m3_s=float(source.sum()), runoff_mean_mm=float(annual_runoff.mean()),
                generated_length_km=float(weights.sum()), reference_length_km=float(ref_weight.sum()),
                reference_points_in_polygon=reference_points_in_polygon)


def score(result, scales):
    candidate, reference = result['routed'], result['reference']
    miss = (candidate == 0) & (reference > 0)
    land = result['land']
    summary = dict(
        island=result['island']['name'], split=result['island']['split'], sites=len(reference), land_cells=int(land.sum()),
        natural_earth_points_in_land_polygon=result['reference_points_in_polygon'],
        natural_earth_positive=int((reference>0).sum()), generated_missing_at_positive=int(miss.sum()),
        mean_natural_earth=float(reference.mean()), runoff_mean_mm=result['runoff_mean_mm'],
        source_q_m3_s=result['source_q_m3_s'], generated_length_km=result['generated_length_km'],
        reference_length_km=result['reference_length_km'],
    )
    for name, scale in scales.items():
        error = scale*candidate-reference
        mapped = np.abs(error[reference > 0])
        summary[name] = dict(mean=float((scale*candidate).mean()),
                             median_bias=float(np.median(error)), mae=float(np.abs(error).mean()),
                             mae_mapped_neighborhoods=float(mapped.mean()) if mapped.size else None)
    return summary


def figure(results, scales, path):
    fig, axes = plt.subplots(2, len(results), figsize=(15, 7.4), layout='constrained',
                             gridspec_kw={'height_ratios': [1.4,1]})
    limit = max(max(region['routed'].max(),region['reference'].max()) for region in results)*1.05
    for col, result in enumerate(results):
        map_axis, scatter = axes[:,col]
        name, split = result['island']['name'], result['island']['split']
        land, x, y = result['land'], result['x'], result['y']
        rows, cols = np.nonzero(land)
        margin = 6
        map_axis.set_title(f'{name}\n{split.capitalize()}', fontsize=11, loc='left')
        half_cell = (x[0,1] - x[0,0])/2
        extent = (x.min()-half_cell, x.max()+half_cell, y.min()-half_cell, y.max()+half_cell)
        map_axis.imshow(np.flipud(land), extent=extent,
                        cmap=matplotlib.colors.ListedColormap(['#dce7ef','#e8e8da']))
        map_axis.add_collection(LineCollection(result['segments'], colors='#367d81', linewidths=.6))
        ref = result['refs']
        map_axis.scatter(*ref.T, c='#b5623b', s=.9, linewidths=0)
        map_axis.set_xlim(x[0,max(0,cols.min()-margin)], x[0,min(x.shape[1]-1,cols.max()+margin)])
        map_axis.set_ylim(y[max(0,rows.min()-margin),0], y[min(y.shape[0]-1,rows.max()+margin),0])
        map_axis.set_axis_off()
        a,b = result['routed'],result['reference']
        for key,color,style in [('unscaled','#72727b',':'),('inherited','#367d81','--'),('fitted','#b5623b','-')]:
            scatter.plot([0,limit], [0,limit*scales[key]], c=color, ls=style, lw=1.3, label=key.title())
        scatter.scatter(a,b,c='#414051',alpha=.38,s=10,linewidths=0)
        scatter.set(xlim=(-.015*limit,limit),ylim=(-.015*limit,limit),xlabel='Generated length')
        if col == 0:
            scatter.set_ylabel('Natural Earth length')
        scatter.grid(alpha=.22)
        scatter.spines[['right','top']].set_visible(False)
        if not b.any():
            scatter.text(.05,.94,'No Natural Earth river samples',transform=scatter.transAxes,va='top',fontsize=8)
    axes[1,-1].legend(frameon=False, loc='upper left', fontsize=8)
    fig.suptitle('Generated and Natural Earth river lengths in 25 km neighborhoods\n'
                 'Teal shows routed channels. Orange shows Natural Earth lines. Lengths are km per 100 km².', fontsize=14)
    fig.savefig(path,dpi=160)
    plt.close(fig)


def run(cache, out):
    settings = json.loads(PLAN.read_text())
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    raw, receipt = source(cache, 'ne_10m_rivers_lake_centerlines.zip', NATURAL_EARTH, 8*1024**2)
    with ZipFile(io.BytesIO(raw)) as archive, TemporaryDirectory() as folder:
        folder = Path(folder)
        for ext in ('.shp','.shx','.dbf'):
            name = 'ne_10m_rivers_lake_centerlines'+ext
            (folder/name).write_bytes(archive.read(name))
        ref = river_points(settings['grid']['reference_step_km'], path=folder/'ne_10m_rivers_lake_centerlines.shp')
    inputs = [receipt]
    raw, receipt = source(cache, 'ne_10m_land.zip', LAND, 8*1024**2)
    inputs.append(receipt)
    with ZipFile(io.BytesIO(raw)) as archive:
        coastline = shapefile.Reader(shp=io.BytesIO(archive.read('ne_10m_land.shp')))
    polygons = {island['id']: island_polygon(coastline, island['anchor']) for island in settings['islands']}
    climate = {}
    for key in ('tavg','prec'):
        name = f'wc2.1_10m_{key}.zip'
        raw, receipt = source(cache, name, WORLDCLIM+name, 64*1024**2)
        inputs.append(receipt)
        climate[key] = ZipFile(io.BytesIO(raw))
    try:
        results = []
        for region in settings['islands']:
            print(f"Routing {region['name']}", file=sys.stderr, flush=True)
            results.append(sample_island(region, settings['grid'], cache, climate, ref, polygons[region['id']]))
    finally:
        for archive in climate.values():
            archive.close()
    dev = [result for result in results if result['island']['split'] == 'development']
    total = sum(v['routed'].sum() for v in dev)
    if total <= 0:
        raise ValueError('No generated river length on development islands')
    inherited = json.loads((ROOT/'data/foraging_model.json').read_text())['aquatic']['map_river_scale']
    scales = dict(unscaled=1., inherited=inherited,
                  fitted=float(sum(v['reference'].sum() for v in dev)/total))
    covered_dev = [result for result in dev if result['reference'].any()]
    covered_total = sum(v['routed'].sum() for v in covered_dev)
    if covered_total <= 0:
        raise ValueError('No overlapping aggregate river length on development islands with reference coverage')
    coverage_sensitivity = float(sum(v['reference'].sum() for v in covered_dev)/covered_total)
    summaries = [score(v,{**scales, 'fitted_excluding_reference_empty_islands': coverage_sensitivity}) for v in results]
    heldout = [row for row in summaries if row['split'] == 'held out']
    transferred = all(row['fitted']['mae'] < min(row['unscaled']['mae'],row['inherited']['mae']) for row in heldout)
    gallery = out/'earth_freshwater_lengths.png'
    figure(results,scales,gallery)
    samples = out/'samples.csv'
    with samples.open('w',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['island','split','latitude','longitude','generated_km_per_100km2','natural_earth_km_per_100km2'])
        for result in results:
            info = result['island']
            lat,lon = inverse(*result['centres'].T, info['anchor'])
            writer.writerows((info['name'],info['split'],float(a),float(b),float(c),float(d))
                             for a,b,c,d in zip(lat,lon,result['routed'],result['reference']))
    receipt = dict(
        protocol_sha256=hashlib.sha256(PLAN.read_bytes()).hexdigest(),
        runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        routing_sha256=hashlib.sha256(Path(routing.__file__).read_bytes()).hexdigest(),
        reference_sampler_sha256=hashlib.sha256((ROOT/'scripts/binford_aquatic_inputs.py').read_bytes()).hexdigest(),
        multipliers=scales, fitted_lower_all_neighborhood_mae_on_both_holdouts=transferred, results=summaries,
        post_hoc_coverage_sensitivity=dict(fitted_excluding_reference_empty_islands=coverage_sensitivity,
            islands=[v['island']['name'] for v in covered_dev],
            mapped_neighborhoods='MAE restricted to places with positive Natural Earth length'),
        inputs=inputs+[src for result in results for src in result['sources']],
        samples_sha256=hashlib.sha256(samples.read_bytes()).hexdigest(),
        figure_sha256=hashlib.sha256(gallery.read_bytes()).hexdigest(),
    )
    (out/'audit.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps({key:receipt[key] for key in ('multipliers','post_hoc_coverage_sensitivity','results')},indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.cache,args.out)
