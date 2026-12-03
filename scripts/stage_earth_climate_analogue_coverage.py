"""Show where the atlas has environmental comparisons in the Earth sample."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from earth_northern_mobility import CLASSES, NEIGHBORS, PLAN, physical
from harvest.export import climate_arrays, surface_months
from local_benchmark_protocol import file_hash, write_json
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load
from stage_seasonal_town_cereal import verified
from stage_town_catchments import REGIONS

DIRECTORY = "earth_climate_coverage"
LAYER = "earth_climate_analogue_coverage"
BANDS = (.5, .75, 1., 1.5)
COLORS = ("#1e6d6c", "#529484", "#98ad83", "#d0a36e", "#a96061")
LABELS = ("Under half the reference distance", "½–under ¾", "¾–under 1", "1–under 1½", "1½ or more")
NOTE = (
    "Colors show distance to the 24th closest Earth observation in a space of coldest and warmest monthly "
    "temperature, annual precipitation and distance to a water edge. The reference distance is the 90th percentile "
    "of distances for Earth observations whose own macroregion was held out. The benchmark found no mobility "
    "class that transferred sufficiently to the northern holdout and all-region comparisons together. "
    "This layer shows environmental coverage. The dashed former steppe outline is used only for reporting."
)


def mean_land(values, land, count):
    total = ndi.uniform_filter(np.where(land, values, 0.), size=5, mode="constant")
    return np.divide(total, count, out=np.zeros_like(total), where=count > 0)


def analyse_atlas(folder, meta, selected, land, reference, threshold):
    a = climate_arrays(folder, selected)
    temperature, rain, _, _ = surface_months(meta | selected, a)
    count = ndi.uniform_filter(land.astype(float), size=5, mode="constant")
    temperature = np.stack([mean_land(t, land, count) for t in temperature])
    prec = mean_land(rain.sum(0), land, count)
    cell_km = meta["width"] / land.shape[1] * meta["mi_per_px"] * 1.609344
    water = ndi.distance_transform_edt(land) * cell_km
    cold, warm = temperature.min(0), temperature.max(0)
    x = physical(cold[land], warm[land], prec[land], water[land])
    ratio = np.full(land.shape, np.nan)
    distance, _ = cKDTree(reference).query(x, k=[NEIGHBORS])
    ratio[land] = distance[:, 0] / threshold
    return dict(coldest=cold, warmest=warm, rain=prec, water_km=water, coverage_ratio=ratio, elevation=a["elev"])


def render_map(target, meta, land, north, elevation, coverage):
    rgb, land_up, size = background(land, elevation, meta)
    indices = np.searchsorted(BANDS, coverage, side="right").astype(np.uint8)
    up = np.asarray(Image.fromarray(indices).resize(size, Image.Resampling.NEAREST))
    palette = np.array([tuple(bytes.fromhex(c[1:])) for c in COLORS], dtype=float) / 255.
    rgb[land_up] = .21 * rgb[land_up] + .79 * palette[up[land_up]]
    image = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
        draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
    y, x = np.nonzero(ndi.binary_dilation(outline(north, land_up, size)) & land_up)
    dash = (x + y) % 12 < 7
    draw.point(list(zip(x[dash], y[dash])), fill="#443d49")
    image.save(target, lossless=True)


def publish(mode, stage, target_data, meta, selected, sources, reference, threshold):
    base = stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz"
    checks = sources["climates"][mode]
    with np.load(verified(base, checks["fields_sha256"]), allow_pickle=False) as g:
        land, north, nodes = (g[k] for k in ("land", "north", "nodes"))
    verified(target_data / "atlas.bin", checks["inputs"]["files"]["atlas.bin"])
    target = target_data / DIRECTORY
    target.mkdir()
    fields = analyse_atlas(target_data, meta, selected, land, reference, threshold)
    ratio = fields["coverage_ratio"]
    if not (np.isfinite(ratio[land]).all() and np.all(ratio[land] >= 0)):
        raise ValueError("Every land cell needs a finite environmental distance")
    render_map(target / "coverage.webp", meta, land, north, fields["elevation"], ratio)
    header = ("row,column,coldest_month_c,warmest_month_c,annual_precip_mm,"
              "distance_to_water_edge_km,reference_distance_ratio")
    values = np.column_stack((*np.nonzero(land), *(fields[k][land] for k in
                ("coldest", "warmest", "rain", "water_km", "coverage_ratio"))))
    np.savetxt(target / "coverage.csv", values, delimiter=",", fmt=("%d", "%d", "%.4f", "%.4f", "%.4f", "%.4f", "%.8f"),
               header=header, comments="")
    result = {}
    settlement = np.zeros(land.size, bool)
    settlement[nodes] = True
    settlement = settlement.reshape(land.shape)
    for name, mask in zip(REGIONS, (north, land & ~north)):
        area, towns = ratio[mask], ratio[mask & settlement]
        result[name] = dict(land_cells=len(area), town_sites=len(towns), supported_land_cells=int((area <= 1).sum()),
                            supported_towns=int((towns <= 1).sum()), median_distance_ratio=float(np.median(area)))
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#443d49", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    layer = dict(id=LAYER, label="Earth climate analogue coverage", group="Livelihoods", kind="categories",
                 file=f"{DIRECTORY}/coverage.webp", items=items, note=NOTE, download=f"{DIRECTORY}/coverage.csv")
    packet = dict(inputs=checks["inputs"], summary=result,
                  atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})
    return (relocate(layer) if mode == "corrected" else layer), packet


def build(stage, earth, output):
    _, meta, previous = input_receipt(stage)
    link_receipt_path = stage / "year_round_town_link_time_receipt.json"
    sources = load(link_receipt_path)
    if (previous["combined_atlas_sha256"] != sources["atlas_sha256"]
            or previous["generated_river_network"] != sources["river_network"]):
        raise ValueError("Use the paired year-round town link stage")
    e = load(earth / "earth_mobility_results.json")
    if e["plan_sha256"] != file_hash(PLAN) or e["qualified_classes"]:
        raise ValueError("This coverage-only stage requires the declared failed transfer test")
    reference_path = verified(earth / "private_reference.npz", e["reference_sha256"])
    with np.load(reference_path, allow_pickle=False) as reference_packet:
        reference, labels = reference_packet["features"], reference_packet["classes"]
        if (reference.shape != (e["audit"]["retained"], 4) or not np.isfinite(reference).all()
                or labels.shape != (len(reference),) or np.any((labels < 0) | (labels >= len(CLASSES)))):
            raise ValueError("Earth support must use the exact finite reference cohort")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    threshold = e["support_distance_p90"]
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=sources["river_network"],
                   earth_results_sha256=file_hash(earth / "earth_mobility_results.json"),
                   source_link_time_sha256=file_hash(link_receipt_path), producer_sha256=file_hash(Path(__file__)),
                   support_distance=threshold, climates={})
    with TemporaryDirectory(prefix="earth-analogue-coverage-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            folder = data if mode == "raw" else data / "corrected"
            layer, result = publish(mode, stage, folder, meta, selected, sources, reference, threshold)
            selected["layers"].append(layer)
            receipt["climates"][mode] = result
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["earth_climate_analogue_coverage"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "earth_climate_analogue_coverage_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "earth_climate_analogue_coverage_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.earth.resolve(), args.out.resolve())
