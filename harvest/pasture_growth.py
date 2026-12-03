"""Season of peak modeled monthly forage growth, with the timing evidence."""

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor

ARCHIVE = Path(__file__).resolve().parents[1] / 'calibration/forage_season_20261121/blind.json'
MODE = 'pasture_growth_peak'
FIELD = 'peak_season'
OCEAN = 255
CLASSES = (
    ('No usable forage', '#d8d5ca'),
    ('Winter', '#5b7cae'),
    ('Spring', '#759d63'),
    ('Summer', '#d39648'),
    ('Autumn', '#996580'),
    ('Peak tied across seasons', '#615465'),
    ('Unresolved timing', '#a7a5a2'),
)


def seasonal_supply(temperature, rain, annual, phenology):
    from .pasture import seasonal_forage
    return seasonal_forage(
        temperature, rain, annual,
        temperature_floor=phenology['temperature_floor_c'],
        temperature_span=phenology['temperature_span_c'],
        rain_half=phenology['rain_half_saturation_mm'],
        rain_memory=phenology.get('rain_memory', 0),
    )


def peak_season(supply):
    """Return one code per cell, grouping 12 bins in solar-year order."""
    supply = np.asarray(supply, float)
    if supply.ndim < 2 or supply.shape[0] != 12:
        raise ValueError('Peak growth requires twelve monthly supply bins')
    unresolved = np.isnan(supply).all(0)
    if (np.isinf(supply).any() or (supply < 0).any()
            or np.any(np.isnan(supply).any(0) != unresolved)):
        raise ValueError('Supply must be finite and nonnegative, or missing in all twelve bins')
    filled = np.where(unresolved[None], 0, supply)
    seasonal_peaks = filled.reshape(4, 3, *supply.shape[1:]).max(1)
    peak = seasonal_peaks.max(0)
    codes = (seasonal_peaks.argmax(0) + 1).astype('uint8')
    codes[np.sum(seasonal_peaks == peak, axis=0) > 1] = 5
    codes[peak == 0] = 0
    codes[unresolved] = 6
    return codes


def timing_evidence(phenology):
    raw = ARCHIVE.read_bytes()
    archived = json.loads(raw)
    setting = [phenology['temperature_floor_c'], phenology['temperature_span_c'],
               phenology['rain_half_saturation_mm'], phenology.get('rain_memory', 0)]
    if not archived['adopt'] or setting != archived['chosen']['variant']:
        raise ValueError('Pasture timing does not match the adopted Earth test')
    return dict(blocks=archived['chosen']['blocks'], baseline=archived['current'],
                adopted=archived['chosen'], archive_sha256=hashlib.sha256(raw).hexdigest(),
                source='reports/FORAGE_SEASON_20261121.md')


def timing_note(evidence):
    chosen = evidence['adopted']
    return (f'The timing curve was compared with FLUXCOM-X plant productivity on {chosen["blocks"]} held-out '
            f'Earth blocks. Median monthly-cycle correlation was {chosen["primary"]:.2f}. '
            f'Peak timing agreed within one month in {chosen["peak"]:.0%} of blocks.')


def append_peak_field(blob, descriptors, codes):
    descriptors[FIELD] = dict(offset=len(blob), dtype='uint8', scale=1., nodata=OCEAN)
    blob.extend(codes.astype('uint8', copy=False).tobytes())


def peak_layer(folder, prefix, meta, codes, evidence):
    colors = np.full((256, 3), (214, 227, 240), dtype='uint8')
    colors[:len(CLASSES)] = [ImageColor.getrgb(color) for _, color in CLASSES]
    image = Image.fromarray(colors[codes]).resize((meta['width'], meta['height']), Image.Resampling.NEAREST)
    filename = MODE + '.webp'
    image.save(folder / filename, lossless=True)
    caption = ('Season containing the modeled peak monthly growth bin. Winter starts at the local winter '
               'solstice, and each season contains three bins.')
    return dict(
        id=MODE, label='Peak forage growth', group='Livelihoods', kind='categories', controls=[],
        file=prefix + filename, caption=caption,
        note=caption + ' ' + timing_note(evidence) + ' Annual usable forage is a separate resource scenario.',
        items=[dict(value=i, label=label, color=color) for i, (label, color) in enumerate(CLASSES)],
    )
