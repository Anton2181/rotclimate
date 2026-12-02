"""One river geometry for atlas consumers, from the published generated network.

``rivers_sim`` contains source-pixel centre-to-centre D8 segments and mean
discharge, including the reference channels retained by the river renderer.
Missing generated geometry is an error; an explicitly empty network is valid.
The 200 m3/s large-channel class is the existing display breakpoint, a size
proxy for the inherited irrigation/boat rules, NOT validated navigability.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

LARGE_CHANNEL_M3S = 200.0


def identity(meta):
    if 'rivers_sim' not in meta:
        raise ValueError('Generated rivers_sim is required; rebuild the river map first')
    if not isinstance(meta['rivers_sim'], list):
        raise ValueError('Generated rivers_sim must be an explicit segment list')
    payload = dict(version=1, source='rivers_sim', width=meta['width'], height=meta['height'],
                   mi_per_px=meta['mi_per_px'], segments=meta['rivers_sim'],
                   large_channel_m3s=LARGE_CHANNEL_M3S)
    encoded = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()
    return dict(source='rivers_sim', sha256=hashlib.sha256(encoded).hexdigest(),
                large_channel_m3s=LARGE_CHANNEL_M3S,
                navigation_status='discharge_size_proxy_not_validated_navigability')


@dataclass
class RiverNetwork:
    channels: np.ndarray
    large: np.ndarray
    discharge_m3s: np.ndarray
    length_km: np.ndarray

    @property
    def streams(self):
        return self.channels & ~self.large


def from_metadata(meta, shape=None):
    """Rasterize all generated segments; preserve length when aggregating grids.

    Each source pixel has one outgoing edge. Shared endpoints/duplicate
    segments do not create extra river length. Discharge uses the largest
    incident segment value. Length belongs to the upstream cell of each edge.
    """
    identity(meta)  # also refuses absent geometry and nonfinite JSON values
    width, height = meta['width'], meta['height']
    if (not isinstance(width, (int, float)) or not isinstance(height, (int, float))
            or width < 1 or height < 1 or int(width) != width or int(height) != height):
        raise ValueError('Positive integer source dimensions required')
    H, W = int(height), int(width)
    if shape is None:
        shape = (H, W)
    if len(shape) != 2 or any(int(v) != v or v < 1 for v in shape):
        raise ValueError('Positive integer raster shape required')
    shape = tuple(map(int, shape))
    scale = float(meta['mi_per_px']) * 1.609344
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError('Positive source pixel scale required')
    channels = np.zeros((H, W), bool)
    discharge = np.zeros((H, W), float)
    length = np.zeros((H, W), float)
    receiver = np.full(H * W, -1, np.int32)
    for segment in meta['rivers_sim']:
        a = np.asarray(segment, float)
        if a.shape != (5,) or not np.isfinite(a).all() or a[4] < 0:
            raise ValueError('Finite [x1,y1,x2,y2,discharge>=0] segments required')
        xy = a[:4].reshape(2, 2) - .5
        if not np.allclose(xy, np.rint(xy), rtol=0, atol=1e-8):
            raise ValueError('River endpoints must be source pixel centres')
        xy = np.rint(xy).astype(int)
        if ((xy < 0).any() or (xy[:, 0] >= W).any() or (xy[:, 1] >= H).any()):
            raise ValueError('River segment lies outside source map')
        dx, dy = xy[1] - xy[0]
        n = max(abs(dx), abs(dy))
        if n == 0 or (dx != 0 and dy != 0 and abs(dx) != abs(dy)):
            raise ValueError('Nonempty straight D8 river segments required')
        xs = xy[0, 0] + np.arange(n + 1) * np.sign(dx)
        ys = xy[0, 1] + np.arange(n + 1) * np.sign(dy)
        src, dst = ys[:-1] * W + xs[:-1], ys[1:] * W + xs[1:]
        if np.any((receiver[src] >= 0) & (receiver[src] != dst)):
            raise ValueError('Generated river pixel has conflicting downstream receivers')
        receiver[src] = dst
        channels[ys, xs] = True
        np.maximum.at(discharge, (ys, xs), a[4])
        np.maximum.at(length, (ys[:-1], xs[:-1]), np.hypot(dx, dy) * scale / n)
    if shape != (H, W):
        yy, xx = np.indices((H, W))
        yy = np.minimum(((yy + .5) * shape[0] / H).astype(int), shape[0] - 1)
        xx = np.minimum(((xx + .5) * shape[1] / W).astype(int), shape[1] - 1)
        c, q, km = np.zeros(shape, bool), np.zeros(shape), np.zeros(shape)
        # A fine output needs connected lines too, rather than separated points.
        if shape[0] > H or shape[1] > W:
            c = ndi.zoom(channels, (shape[0] / H, shape[1] / W), order=0)
            q = ndi.zoom(discharge, (shape[0] / H, shape[1] / W), order=0)
        else:
            np.logical_or.at(c, (yy, xx), channels)
            np.maximum.at(q, (yy, xx), discharge)
        np.add.at(km, (yy, xx), length)
        channels, discharge, length = c, q, km
    return RiverNetwork(channels, channels & (discharge >= LARGE_CHANNEL_M3S), discharge, length)


def metadata_from_result(result):
    """Portable generated geometry accompanying a simulation/cache."""
    from .routing import fine_discharge, segments
    q, receiver, land, reference = fine_discharge(result)
    H, W = land.shape
    return dict(width=W, height=H, mi_per_px=result.params.map_width_mi / W,
                rivers_sim=segments(q, receiver, land, always=reference))


def from_result(result, shape=None):
    """The same generated network for static renders made directly from a solve."""
    return from_metadata(metadata_from_result(result), shape)


def metadata_from_cache(cache):
    if 'river_network_json' not in cache:
        raise ValueError('Climate cache lacks generated rivers; regenerate it, rather than use drawn rivers')
    meta = json.loads(str(cache['river_network_json']))
    identity(meta)
    return meta


def require_harvest_network(data, meta):
    """Prevent a new river graph being combined with old drawn-river harvests."""
    path = Path(data) / 'harvest_provenance.json'
    try:
        receipt = json.loads(path.read_text())
        recorded = receipt['geography']['river_network']
        expected = identity(meta)
        source_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        valid = (recorded == expected
                 and receipt['inputs']['sources']['rotclimate/river_network.py'] == source_hash
                 and receipt['fingerprint'] == meta['harvest']['fingerprint'])
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        valid = False
    if not valid:
        raise ValueError('Rebuild Harvest from this generated river network before building dependent maps')


def water_distance(meta, land, lakes=None):
    """Kilometres to generated channels/lakes; no invented water at empty edges."""
    network = from_metadata(meta, np.asarray(land).shape)
    water = network.channels & np.asarray(land, bool)
    if lakes is not None:
        water |= np.asarray(lakes, bool)
    if not water.any():
        return np.full(water.shape, np.inf)
    km = float(meta['width']) / water.shape[1] * meta['mi_per_px'] * 1.609344
    return ndi.distance_transform_edt(~water) * km


def irrigation(meta, land, elevation=None, hand_h0=5.0):
    """Existing distance/HAND response, using generated small/large channels."""
    land = np.asarray(land, bool)
    network = from_metadata(meta, land.shape)
    km = float(meta['width']) / land.shape[1] * meta['mi_per_px'] * 1.609344
    large, small = network.large & land, network.streams & land
    dn = ndi.distance_transform_edt(~large) * km if large.any() else np.full(land.shape, np.inf)
    ds = ndi.distance_transform_edt(~small) * km if small.any() else np.full(land.shape, np.inf)
    value = np.maximum(np.exp(-dn / 6), .6 * np.exp(-ds / 2.5))
    if elevation is not None and (large | small).any():
        z = np.asarray(elevation, float)
        if z.shape != land.shape or not np.isfinite(z[land]).all() or hand_h0 <= 0:
            raise ValueError('Finite matching land elevation and positive HAND scale required')
        _, (iy, ix) = ndi.distance_transform_edt(~(large | small), return_indices=True)
        value *= np.exp(-np.maximum(z - z[iy, ix], 0) / hand_h0)
    return np.where(land, value, 0)
