"""Pair published and generated-river FORGE packets on identical r71 land."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, TwoSlopeNorm
from matplotlib.patches import Patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from foraging.validation import read_packet, sha

PLAN = ROOT / 'calibration/forager_binford_20261031/river_variability_audit.json'
TRANSITIONS = ('Neither run', 'Generated run only', 'Drawn run only', 'Both runs')
TRANSITION_COLORS = ('#d4d7d0', '#31857c', '#b66148', '#514778')
UNCHANGED_FIELDS = (
    'land_fraction', 'cell_area_km2', 'annual_npp_gdm_m2',
    'annual_plant_kgdm_km2', 'annual_meat_kgdm_km2', 'phenology_uniform_fallback',
    'aquatic_coast_weight', 'aquatic_sst_c', 'aquatic_lake_share',
)


def quantiles(values, weights, probs):
    if not values.size:
        return [None] * len(probs)
    order = np.argsort(values, kind='stable')
    cumulative = np.cumsum(weights[order], dtype=float)
    return [float(v) for v in values[order][np.searchsorted(cumulative, cumulative[-1] * np.asarray(probs))]]


def compare(reference, generated):
    old_meta, old = read_packet(reference)
    new_meta, new = read_packet(generated)
    for folder, meta in ((reference, old_meta), (generated, new_meta)):
        if (sha(folder / 'atlas.bin') != meta['original_climate_sha256']
                or meta['original_climate_sha256'] != meta['inputs']['climate_sha256']):
            raise ValueError(f'Climate input differs from foraging metadata at {folder}')
        if hashlib.sha256(json.dumps(meta['inputs'], sort_keys=True).encode()).hexdigest() != meta['fingerprint']:
            raise ValueError(f'Invalid foraging input fingerprint at {folder}')
    for key in ('parameters', 'run', 'width', 'height', 'shape', 'original_climate_sha256'):
        if old_meta[key] != new_meta[key]:
            raise ValueError(f'Cannot pair foraging results with different {key}')
    for key in ('world_params_sha256', 'analysis_shape', 'native_shape'):
        if old_meta['inputs'][key] != new_meta['inputs'][key]:
            raise ValueError(f'Cannot pair foraging results with different {key}')
    for source in ('foraging/models.py', 'foraging/forcing.py'):
        if old_meta['inputs']['sources'][source] != new_meta['inputs']['sources'][source]:
            raise ValueError(f'Cannot pair results with different {source}')
    old_physics = old_meta['inputs']['physical_metadata']
    new_physics = dict(new_meta['inputs']['physical_metadata'])
    network = new_physics.pop('river_network')
    if network['source'] != 'rivers_sim' or new_physics != old_physics:
        raise ValueError('Expected the generated river network as the only physical metadata change')
    for key in UNCHANGED_FIELDS:
        np.testing.assert_array_equal(new[key], old[key], err_msg=key)

    land = old['land_fraction'] > 0
    for fields in (old, new):
        for key in ('converged', 'unsupported'):
            if not np.isin(fields[key][land], [0, 1]).all():
                raise ValueError(f'Invalid {key} flag on land')
    area = old['cell_area_km2'][land].astype(float)
    transition = 2 * old['converged'][land] + new['converged'][land]
    paired_support = (old['unsupported'][land] == 0) & (new['unsupported'][land] == 0)
    fresh_scale = old_meta['parameters']['aquatic']['a_fresh_kgdm_km2_year']
    fresh_change = fresh_scale * (new['aquatic_river_index'][land].astype(float) - old['aquatic_river_index'][land])
    total_change = new['aquatic_annual_aquatic_kgdm_km2'][land].astype(float) - old['aquatic_annual_aquatic_kgdm_km2'][land]
    np.testing.assert_allclose(total_change, fresh_change, rtol=2e-6, atol=4e-4)
    cv_change = 100 * (new['density_cv'][land].astype(float) - old['density_cv'][land])

    def summary(fields):
        density = fields['density_people_km2'][land].astype(float)
        people = area * density
        count = people.sum()
        supported = fields['unsupported'][land] == 0
        return dict(
            converged_land_share=float(area[fields['converged'][land] == 1].sum() / area.sum()),
            density_cv_percentiles_10_50_90=quantiles(100 * fields['density_cv'][land][supported], area[supported], [.1,.5,.9]),
            scenario_people=float(count),
            fish_energy_share=float(np.sum(fields['fish_share'][land] * people) / count) if count > 0 else None,
        )

    rows = []
    for code, label in enumerate(TRANSITIONS):
        select = transition == code
        supported = select & paired_support
        rows.append(dict(
            transition=label,
            cells=int(select.sum()),
            land_share=float(area[select].sum() / area.sum()),
            median_fresh_supply_change=quantiles(fresh_change[select], area[select], [.5])[0],
            median_absolute_cv_change_pp=quantiles(abs(cv_change[supported]), area[supported], [.5])[0],
        ))

    def plane(values, support):
        field = np.full(land.shape, np.nan)
        field[land] = np.where(support, values, np.nan)
        return field

    density_delta = new['density_people_km2'][land].astype(float) - old['density_people_km2'][land]
    stats = dict(
        land_cells=int(land.sum()), land_area_km2=float(area.sum()),
        supported_in_both_land_share=float(area[paired_support].sum() / area.sum()),
        drawn=summary(old), generated=summary(new), transitions=rows,
        mean_fresh_supply_change=float(np.average(fresh_change, weights=area)),
        median_absolute_density_change=quantiles(abs(density_delta), area, [.5])[0],
        climate_sha256=old_meta['original_climate_sha256'], river_network=network,
        foraging_packets=[dict(binary_sha256=m['binary_sha256'], fingerprint=m['fingerprint']) for m in (old_meta, new_meta)],
    )
    return stats, (plane(transition, True), plane(cv_change, paired_support), plane(fresh_change, True))


def draw(results, path):
    fig = plt.figure(figsize=(15, 6.3), layout='constrained')
    grid = fig.add_gridspec(3, 3, height_ratios=(1, 1, .22))
    axes = np.array([[fig.add_subplot(grid[row, col]) for col in range(3)] for row in range(2)])
    footers = [fig.add_subplot(grid[2, col]) for col in range(3)]
    for footer in footers:
        footer.set_axis_off()
    transition_map = ListedColormap(TRANSITION_COLORS)
    titles = ('Annual state met convergence', 'Change in density variability', 'Change in freshwater food supply')
    for col, title in enumerate(titles):
        axes[0, col].set_title(title, fontsize=11, loc='left')
    for row, climate in enumerate(results):
        (transition, cv, fish) = results[climate][1]
        for axis in axes[row]:
            axis.set_facecolor('#dce7ef')
            axis.set_xticks([])
            axis.set_yticks([])
            for spine in axis.spines.values():
                spine.set_visible(False)
        axes[row, 0].set_ylabel(climate, fontsize=11)
        axes[row, 0].imshow(transition, cmap=transition_map, vmin=-.5, vmax=3.5, interpolation='nearest')
        variability = axes[row, 1].imshow(cv, cmap='PuOr_r', norm=TwoSlopeNorm(0, vmin=-25, vmax=25), interpolation='nearest')
        supply = axes[row, 2].imshow(fish, cmap='BrBG', norm=TwoSlopeNorm(0, vmin=-250, vmax=250), interpolation='nearest')
    footers[0].legend(
        handles=[Patch(color=color, label=label) for color, label in zip(TRANSITION_COLORS, TRANSITIONS)],
        loc='center', ncol=2, frameon=False, fontsize=8,
    )
    for footer, raster, label in (
        (footers[1], variability, 'CV percentage points'),
        (footers[2], supply, 'kg dry matter per km² per year'),
    ):
        bar_axis = footer.inset_axes([.08, .68, .84, .19])
        bar = fig.colorbar(raster, cax=bar_axis, orientation='horizontal', extend='both')
        bar.ax.tick_params(labelsize=8, length=3)
        footer.text(.5, .08, label, fontsize=9, ha='center', transform=footer.transAxes)
    fig.suptitle('Foraging sensitivity to generated rivers in r71\nChanges are relative to the drawn-river runs', fontsize=14)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def run(atlas, staging, out):
    results = {
        'Raw climate': compare(atlas/'data', staging/'raw/data'),
        'Earth-corrected': compare(atlas/'data/corrected', staging/'corrected/data'),
    }
    out.mkdir(parents=True, exist_ok=True)
    image = out/'foraging_river_variability.png'
    draw(results, image)
    rows = [dict(climate=climate, **row) for climate, (stats, _) in results.items() for row in stats['transitions']]
    table = out/'transitions.csv'
    with table.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    receipt = dict(plan_sha256=sha(PLAN), script_sha256=sha(Path(__file__)),
                   results={key: stats for key, (stats, _) in results.items()}, figure_sha256=sha(image), table_sha256=sha(table))
    (out/'audit.json').write_text(json.dumps(receipt, indent=2, allow_nan=False) + '\n')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas', type=Path, default=ROOT/'atlases/earth_fit')
    parser.add_argument('--staging', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    run(args.atlas, args.staging, args.out)
