"""Compare a published generated river network with its drawing reference.

Writes a geometry/provenance audit and a diagnostic map, never atlas assets.
This is not an Earth accuracy test or a food/navigation calibration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run(atlas, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from rotclimate.geography import source_layers
    from rotclimate.river_network import from_metadata, identity, water_distance
    import rotclimate.river_network as kernel
    path = Path(atlas) / 'data/atlas.json'
    meta = json.loads(path.read_text())
    layers = source_layers(); land = layers['land']; drawn = layers['rivers'] & land
    net = from_metadata(meta, land.shape)
    generated = net.channels & land
    added = generated & ~drawn
    old_water = drawn | layers['lake']
    km_px = meta['width'] / land.shape[1] * meta['mi_per_px'] * 1.609344
    old_distance = ndi.distance_transform_edt(~old_water) * km_px if old_water.any() else np.full(land.shape, np.inf)
    new_distance = water_distance(meta, land, layers['lake'])
    delta = old_distance - new_distance
    report = dict(status='generated_river_geometry_audit_not_earth_validation',
                  producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  river_kernel_sha256=hashlib.sha256(Path(kernel.__file__).read_bytes()).hexdigest(),
                  atlas_metadata_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  river_network=identity(meta), source_shape=list(land.shape),
                  drawn_reference_land_cells=int(drawn.sum()), generated_land_cells=int(generated.sum()),
                  generated_only_land_cells=int(added.sum()), large_channel_land_cells=int((net.large & land).sum()),
                  generated_river_length_km=float((net.length_km * land).sum()),
                  land_share_water_distance_decreased=float(np.mean(delta[land] > 1e-10)),
                  median_water_distance_km_before=float(np.median(old_distance[land])),
                  median_water_distance_km_after=float(np.median(new_distance[land])),
                  missing_generated_geometry_falls_back_to_drawing=False,
                  empirical_navigation_or_food_validation=False, atlas_assets_changed=False)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5), constrained_layout=True)
    for ax in axes:
        background = np.where(land, .92, .75)
        ax.imshow(background, cmap='gray', vmin=0, vmax=1)
        ax.set_axis_off()
    colors = np.zeros(land.shape + (4,))
    colors[drawn] = [.13, .32, .55, 1]
    axes[0].imshow(colors); axes[0].set_title('Drawn reference')
    colors[:] = 0; colors[generated] = [.13, .32, .55, 1]
    axes[1].imshow(colors); axes[1].set_title('Generated network used by consumers')
    value = np.ma.masked_where(~land, delta)
    im = axes[2].imshow(value, cmap='RdBu', vmin=-20, vmax=20)
    axes[2].set_title('Change in distance to freshwater')
    fig.colorbar(im, ax=axes[2], shrink=.6, label='km closer (+) / farther (−)')
    fig.suptitle('Generated rivers across the settlement and resource pipeline', fontsize=15)
    fig.supxlabel('Geometry audit of the selected atlas; not a new Earth accuracy result. Large-channel discharge is a navigation scenario.')
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / 'river_consistency.png', dpi=160); plt.close(fig)
    report['figure_sha256'] = hashlib.sha256((out / 'river_consistency.png').read_bytes()).hexdigest()
    (out / 'audit.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--atlas', type=Path, default=ROOT / 'atlases/earth_fit')
    p.add_argument('--out', type=Path, default=ROOT / 'output/generated_rivers_20261202')
    a = p.parse_args(); run(a.atlas, a.out)
