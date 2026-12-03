"""Assemble the Earth-fit map layers from matched generated-river packets."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import layer_files, relocate
from add_foraging_variability import add as add_variability
from add_language_layers import add as add_languages
from add_regional_heartland_density import add as add_heartland
from build_pasture_maps import main as build_pasture
from foraging.validation import verify as verify_foraging
from local_benchmark_protocol import file_hash, identity, write_json
from rotclimate.river_network import identity as river_identity, require_harvest_network

MODEL_GROUPS = {"Harvest", "Population", "Foraging"}
PACKETS = ("harvest", "population", "foraging")
MAP_IDS = ("population_heartland_regions", "language_regional_richness",
           "forage_density_variability", "forage_lifeway", "pasture_growth_peak")
STATIC = (
    "around_koppen.webp", "around_year.gif", "initialization_check.png", "labels.png",
    "places_climate.csv", "towns.svg", "whittaker_diagram.png",
    "winds12.npz", "year_growing.gif", "year_precipitation.gif", "year_temperature.gif",
    "year_vapour.gif", "vectors/dejure_claims.geojson",
)
SIDE_MODULES = (
    "farm-work.js", "administration.js", "administrative-hierarchy.js", "coverage.js",
    "presence-mobility.js", "settled-reach.js",
)


def read(path):
    return json.loads(path.read_text())


def copy_files(source, destination, names):
    for name in sorted(set(names)):
        file = Path(name)
        if file.is_absolute() or ".." in file.parts:
            raise ValueError(f"Unexpected atlas path {file}")
        target = destination / file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / file, target)


def verify_inputs(folder, selected, published, expected_network):
    require_harvest_network(folder, selected)
    if river_identity(selected) != expected_network:
        raise ValueError(f"Generated river geometry differs at {folder}")
    expected_hash = file_hash(published)
    climate_hash, harvest_hash, harvest_metadata = (
        file_hash(folder / name) for name in ("atlas.bin", "harvest.bin", "harvest.json"))
    harvest = read(folder / "harvest_provenance.json")
    if climate_hash != expected_hash or harvest["inputs"]["climate_sha256"] != climate_hash:
        raise ValueError(f"Climate and Harvest differ at {folder}")
    for name, metadata_key, binary_key in (("population", "harvest_metadata_sha256", "harvest_sha256"),
                                          ("foraging", "province_metadata_sha256", "province_binary_sha256")):
        packet = read(folder / f"{name}.json")
        inputs = packet["inputs"]
        if (packet["fingerprint"] != selected[name]["fingerprint"]
                or packet["fingerprint"] != identity(inputs)
                or packet["binary_sha256"] != file_hash(folder / f"{name}.bin")
                or inputs["climate_sha256"] != climate_hash
                or inputs[binary_key] != harvest_hash or inputs[metadata_key] != harvest_metadata
                or inputs["physical_metadata"]["river_network"] != expected_network):
            raise ValueError(f"{name} packet and scenario disagree at {folder}")
    verify_foraging(folder, selected)
    return dict(climate_sha256=climate_hash, harvest_sha256=harvest_hash,
                packet_fingerprints={name: selected[name]["fingerprint"] for name in PACKETS})


def add_mode(atlas_data, baseline_data, selected, archive, mode, network):
    folder = archive / mode / "data"
    local = read(folder / "atlas.json")
    if any(selected[key] != local[key] for key in ("arrays", "lapse12", "cell_px")):
        raise ValueError(f"{mode} has different physical array descriptors")
    corrected = mode == "corrected"
    prefix = "corrected/" if corrected else ""
    inputs = verify_inputs(folder, local, baseline_data / f"{prefix}atlas.bin", network)
    staged = [layer for layer in local["layers"] if layer["group"] in MODEL_GROUPS]
    copy_files(folder, atlas_data / prefix,
               [file for layer in staged for file in layer_files(layer)]
               + [file.name for file in folder.iterdir()
                  if file.is_file() and file.name != "atlas.json" and file.suffix in (".json", ".bin", ".csv", ".webp")
                  and not file.name.startswith("reach_")])
    selected["layers"] = [layer for layer in selected["layers"]
                          if layer["group"] not in MODEL_GROUPS | {"Languages", "Political reach"}]
    copy_files(baseline_data, atlas_data, [file for layer in selected["layers"] for file in layer_files(layer)])
    selected["layers"] += [relocate(layer) if corrected else layer for layer in staged]
    for name in PACKETS:
        selected[name] = {**local[name], **{key: prefix + local[name][key] for key in ("binary", "metadata")}}
    selected.pop("reach", None)
    return inputs


def client(atlas):
    source = ROOT / "atlas"
    page = (source / "index.html").read_text()
    for filename in SIDE_MODULES:
        page = page.replace(f'<script src="{filename}"></script>\n', "")
    page = page.replace('<script src="pasture.js"></script>',
                        '<script src="pasture.js" data-pasture-enabled></script>', 1)
    lazy_figure = r'<figure><img data-src="data/([^"]+)"[^>]*><figcaption>.*?</figcaption></figure>'
    page = re.sub(lazy_figure, lambda item: item[0] if (atlas / "data" / item[1]).is_file() else "", page)
    heading = '<h1>Rotclimate Atlas</h1>'
    notice = ('<p class="note">Generated-river staging build · r71 climate. Includes rebuilt population, '
              'foraging, pasture and language layers. Political and administrative maps are pending a release rebuild. '
              '<a href="../earth_evidence/settlement_calibration/#footprint-evidence">Earth evidence for city footprints</a>.</p>')
    (atlas / "index.html").write_text(page.replace(heading, heading + "\n    " + notice, 1))
    copy_files(source, atlas, [p.name for p in source.glob("*.js") if p.name not in SIDE_MODULES])


def assemble(published, archive, footprints, stage):
    atlas = stage / "atlases/earth_fit"
    data = atlas / "data"
    data.mkdir(parents=True)
    baseline = published / "data"
    baseline_catalog = baseline / "atlas.json"
    meta = read(baseline_catalog)
    if meta.get("physics_profile") != "r71":
        raise ValueError("This staging build expects the published r71 climate")
    network = river_identity(meta)
    corrected = meta["corrected_climate"]
    inputs = {mode: add_mode(data, baseline, selected, archive, mode, network)
              for mode, selected in (("raw", meta), ("corrected", corrected))}
    for field in ("gifs", "downloads"):
        references = corrected.get(field, {})
        corrected[field] = {key: file for key, file in references.items()
                            if (data / file).is_file() or file.endswith(".gif")}
        copy_files(baseline, data, [file for file in corrected[field].values() if file.endswith(".gif")])
    corrected["note"] = (
        "Climate, Harvest, population, foraging and pasture use the Earth-trained temperature and local rain correction. "
        "The language layers show the Earth-corrected scenario in both climate views. Winds and sea surface use the raw simulation."
    )
    meta.pop("languages", None)
    copy_files(baseline, data, [file for file in STATIC if (baseline / file).is_file()])
    copy_files(published, atlas, ["params.json"])
    write_json(data / "atlas.json", meta)
    add_heartland(atlas)
    add_variability(atlas)
    add_languages(atlas)
    build_pasture(stage / "atlases", stage / "output/pasture_maps_20261104")
    client(atlas)
    evidence = stage / "atlases/earth_evidence/settlement_calibration"
    shutil.copytree(footprints, evidence)
    for directory in (Path("atlases"), Path("atlases/earth_evidence")):
        source = published.parent.parent / directory / "index.html"
        if source.is_file():
            shutil.copyfile(source, stage / directory / "index.html")
    reports = ("FORAGING_20261027.md", "PASTURE_RESOURCES_20261104.md", "PEAK_FORAGE_GROWTH_20261202.md",
               "LANGUAGE_AREAS_20261101.md", "REGIONAL_HEARTLAND_DENSITY_20261202.md",
               "GENERATED_RIVER_CONSUMERS_20261202.md")
    copy_files(ROOT / "reports", stage / "reports", reports)

    meta = read(data / "atlas.json")
    pasture = read(data / "pasture.json")
    raw_layers = {layer["id"]: layer for layer in meta["layers"]}
    checks = {}
    for mode in ("raw", "corrected"):
        layers = deepcopy(raw_layers)
        if mode == "corrected":
            layers.update({layer["id"]: layer for layer in meta["corrected_climate"]["layers"]})
        layers.update({layer["id"]: layer for layer in pasture["packets"][mode]["layers"]})
        for layer in layers.values():
            for file in layer_files(layer):
                if not (data / file).is_file():
                    raise ValueError(f"{mode} layer {layer['id']} lacks {file}")
        checks[mode] = {id: {file: file_hash(data / file) for file in layer_files(layers[id])} for id in MAP_IDS}
    write_json(stage / "stage_receipt.json", dict(
        status="verified_combined_generated_river_staging", baseline_atlas_sha256=file_hash(baseline_catalog),
        combined_atlas_sha256=file_hash(data / "atlas.json"), generated_river_network=network, climate_inputs=inputs,
        models=checks, footprint_page_sha256=file_hash(evidence / "index.html"),
        footprint_scores_sha256=file_hash(evidence / "footprint_scores.csv"), staging_only=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", type=Path, required=True, help="Reference Earth-fit atlas folder")
    parser.add_argument("--packets", type=Path, required=True, help="Matching raw/data and corrected/data packets")
    parser.add_argument("--footprints", type=Path, required=True, help="Earth settlement evidence with the footprint study")
    parser.add_argument("--out", type=Path, required=True, help="Fresh folder for the staged site")
    args = parser.parse_args()
    output = args.out.resolve()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="earth-fit-stage-", dir=output.parent) as tmp:
        stage = Path(tmp) / "bundle"
        assemble(args.published.resolve(), args.packets.resolve(), args.footprints.resolve(), stage)
        stage.rename(output)
    print(output / "stage_receipt.json")


if __name__ == "__main__":
    main()
