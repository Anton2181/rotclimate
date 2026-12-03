"""Extend completed atlases with the regional heartland population map."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from harvest.export import climate_arrays
from population.export import decode_harvest, sha
from population.heartland_regions import MODE, regional_layer


def add(atlas):
    data = atlas/'data'
    catalog = data/'atlas.json'
    meta = json.loads(catalog.read_text())
    selections = [meta] + ([meta['corrected_climate']] if meta.get('corrected_climate') else [])
    for selected in selections:
        prefix = Path(selected['population']['binary']).parent
        folder = data/prefix
        packet = json.loads((folder/'population.json').read_text())
        expected = packet['inputs']
        if (packet['fingerprint'] != selected['population']['fingerprint']
                or sha(folder/'population.bin') != packet['binary_sha256']
                or sha(folder/'atlas.bin') != expected['climate_sha256']
                or sha(folder/'harvest.bin') != expected['harvest_sha256']
                or sha(folder/'harvest.json') != expected['harvest_metadata_sha256']):
            raise ValueError(f'Population packet and climate inputs differ at {folder}')
        area_spec = packet['arrays']['area']
        shape = tuple(area_spec['shape'])
        area = np.frombuffer((folder/'population.bin').read_bytes(),dtype='<f4',
                             offset=area_spec['offset'],count=int(np.prod(shape))).reshape(shape)
        hm, harvest = decode_harvest(folder)
        climate = climate_arrays(folder, selected)
        budget = hm['summary']['population']['endemic']['central']
        layer = regional_layer(folder, meta, area, harvest, climate, budget)
        for key in ('file','download'):
            layer[key] = (prefix/layer[key]).as_posix()
        selected['layers'] = [row for row in selected['layers'] if row['id'] != MODE] + [layer]
    catalog.write_text(json.dumps(meta))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('atlases',nargs='+',type=Path)
    for atlas in parser.parse_args().atlases:
        add(atlas)
