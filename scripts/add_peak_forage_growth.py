"""Extend completed pasture packets with a peak-growth season view."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
from harvest.export import climate_arrays, surface_months
from harvest.pasture_growth import (FIELD, MODE, OCEAN, append_peak_field, peak_layer,
                                   peak_season, seasonal_supply, timing_evidence)
from local_benchmark_protocol import file_hash, write_json


OLD_NOTE = 'Annual supply inherits current NPP and forage assumptions; seasonal growth is an uncalibrated proxy.'
NEW_NOTE = 'Annual supply inherits current NPP and forage assumptions. Seasonal timing uses an Earth-tested plant productivity proxy.'


def prepare_packet(data, meta, mode, packet, spec):
    pre = '' if mode == 'raw' else 'corrected/'
    folder = data / pre
    selected = meta
    if mode == 'corrected':
        selected = {**meta, **{key:meta['corrected_climate'][key] for key in ('arrays','lapse12','cell_px','harvest')}}
    if (selected['harvest']['fingerprint'] != packet['expected_harvest_fingerprint']
            or file_hash(folder/'harvest.bin') != packet['expected_harvest_binary_sha256']):
        raise ValueError(f'{mode} Harvest differs from pasture inputs')
    expected_climate, = (value for path,value in packet['inputs_sha256'].items() if Path(path).name == 'atlas.bin')
    if file_hash(folder/'atlas.bin') != expected_climate:
        raise ValueError(f'{mode} climate differs from pasture inputs')
    binary = data / packet['binary']
    grid = data / packet['grid']
    if file_hash(binary) != packet['binary_sha256'] or file_hash(grid) != packet['grid_sha256']:
        raise ValueError(f'{mode} pasture grid differs from its manifest')
    with np.load(grid) as stored:
        fields = {key:stored[key] for key in stored.files if key != FIELD}
    land = fields['land']
    if tuple(packet['shape']) != land.shape or land.dtype != bool:
        raise ValueError(f'{mode} pasture grid differs from its recorded shape or land mask')
    base = binary.read_bytes()
    descriptors = packet['fields']
    for key, dtype in (('land','u1'),('annual_dm','<f4')):
        raw = np.frombuffer(base, dtype=dtype, count=land.size, offset=descriptors[key]['offset']).reshape(land.shape)
        np.testing.assert_array_equal(raw, fields[key])
    temperature, rain, _, _ = surface_months(selected, climate_arrays(folder, selected))
    annual = fields['annual_dm'][land]
    supply, resolved = seasonal_supply(temperature[:,land],rain[:,land],annual,spec['phenology'])
    positive = resolved & (annual > 0)
    lean = np.full(annual.shape,np.nan)
    lean[positive] = np.min(supply[:,positive], axis=0)/(annual[positive]/12.)
    np.testing.assert_allclose(lean, fields['lean_fraction'][land], rtol=2e-6, atol=1e-8)
    codes = np.full(land.shape,OCEAN,'u1')
    codes[land] = peak_season(supply)
    if FIELD in descriptors:
        end = descriptors[FIELD]['offset']
        if end+land.size != len(base):
            raise ValueError('Existing peak season must be the final field')
        base = base[:end]
    blob = bytearray(base)
    append_peak_field(blob, descriptors, codes)
    return blob, fields, codes, binary, grid, folder, pre


def add(atlas):
    data = atlas/'data'
    meta = json.loads((data/'atlas.json').read_text())
    catalog = data/'pasture.json'
    manifest = json.loads(catalog.read_text())
    spec = manifest['specification']
    evidence = timing_evidence(spec['phenology'])
    prepared = {mode:prepare_packet(data,meta,mode,packet,spec) for mode,packet in manifest['packets'].items()}
    for mode, (blob, fields, codes, binary, grid, folder, pre) in prepared.items():
        packet = manifest['packets'][mode]
        binary.write_bytes(blob)
        np.savez_compressed(grid, **fields, **{FIELD:codes})
        packet['binary_sha256'] = file_hash(binary)
        packet['grid_sha256'] = file_hash(grid)
        layers = [layer for layer in packet['layers'] if layer['id'] != MODE]
        for layer in layers:
            for entry in [layer, *layer.get('variants',{}).get('options',[])]:
                entry['note'] = entry['note'].replace(OLD_NOTE,NEW_NOTE)
        growth = peak_layer(folder,pre,meta,codes,evidence)
        packet['image_sha256'][growth['file']] = file_hash(data / growth['file'])
        packet['layers'] = layers + [growth]
    manifest['growth_evidence'] = evidence
    manifest['peak_growth_export_sha256'] = {
        'scripts/add_peak_forage_growth.py':file_hash(Path(__file__)),
        'harvest/pasture_growth.py':file_hash(ROOT/'harvest/pasture_growth.py'),
    }
    write_json(catalog,manifest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('atlases', nargs='+', type=Path)
    for atlas in parser.parse_args().atlases:
        add(atlas)
