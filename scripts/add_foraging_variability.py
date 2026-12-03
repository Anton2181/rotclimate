"""Add the variability map to completed atlases using stored foraging fields."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from foraging.validation import read_packet, sha
from foraging.variability import MODE, variability_layer
from rotclimate.geography import source_layers


def add(atlas):
    data = atlas / 'data'
    catalog = data / 'atlas.json'
    meta = json.loads(catalog.read_text())
    coast = source_layers()['land']
    for selected in [meta] + ([meta['corrected_climate']] if meta.get('corrected_climate') else []):
        prefix = Path(selected['foraging']['binary']).parent
        folder = data / prefix
        packet, fields = read_packet(folder)
        if (packet['fingerprint'] != selected['foraging']['fingerprint']
                or packet['original_climate_sha256'] != sha(folder/'atlas.bin')):
            raise ValueError(f'Foraging packet does not match the atlas climate in {folder}')
        land = fields['land_fraction'] > 0
        layer = variability_layer(folder, fields, land, coast, meta, packet['run']['averaging_years'])
        layer['file'] = (prefix / layer['file']).as_posix()
        layers = [row for row in selected['layers'] if row['id'] != MODE]
        selected['layers'] = layers + [layer]
    catalog.write_text(json.dumps(meta))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('atlases', nargs='+', type=Path)
    for atlas in parser.parse_args().atlases:
        add(atlas)
