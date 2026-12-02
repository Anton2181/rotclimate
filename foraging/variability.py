"""Map the run's stored variation in annual forager density."""

import numpy as np
from PIL import Image, ImageColor


MODE = 'forage_density_variability'
BANDS = (
    (0.05, '#f3eddf', 'Under 5%'),
    (0.15, '#ded5e9', '5% to under 15%'),
    (0.30, '#ae9ac6', '15% to under 30%'),
    (0.50, '#79588e', '30% to under 50%'),
    (np.inf, '#452756', '50% or more'),
)
UNSUPPORTED = '#bfc3c0'
SEA = (214, 227, 240)


def variability_layer(data, fields, land, coast, meta, averaging_years):
    cv = fields['density_cv']
    unsupported = (fields['unsupported'] == 1) & land
    supported = land & ~unsupported
    if not np.isfinite(cv[supported]).all() or (cv[supported] < 0).any():
        raise ValueError('Foraging density variability requires finite nonnegative CV on supported land')
    colors = np.array([ImageColor.getrgb(color) for _, color, _ in BANDS], dtype=np.uint8)
    cuts = [upper for upper, _, _ in BANDS[:-1]]
    rgb = np.full(land.shape + (3,), SEA, dtype=np.uint8)
    rgb[supported] = colors[np.searchsorted(cuts, cv[supported], side='right')]
    rgb[unsupported] = ImageColor.getrgb(UNSUPPORTED)
    image = Image.fromarray(rgb).resize((meta['width'], meta['height']), Image.Resampling.NEAREST)
    if coast.shape == (meta['height'], meta['width']):
        pixels = np.array(image)
        pixels[~coast] = SEA
        image = Image.fromarray(pixels)
    image.save(data / f'{MODE}.webp', 'WEBP', lossless=True)
    return dict(
        id=MODE, file=f'{MODE}.webp', label='Foraging density variability', kind='categories', group='Foraging',
        items=[dict(color=color, label=label) for _, color, label in BANDS]
              + [dict(color=UNSUPPORTED, label='Unsupported throughout the window')],
        controls=[],
        note=(f'Standard deviation of annual scenario density divided by its mean over the final reporting window '
              f'(up to {averaging_years} years). The model repeats the same climate each year. Numerical floor years '
              'count toward variability in cells that also support positive density. This measures variation within a '
              'run. The place card shows whether the annual state met the separate convergence criterion.'),
    )
