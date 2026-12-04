"""Add validated Earth ice spans to the staged atlas without changing settlement inputs."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from scipy import ndimage as ndi

from earth_satellite_lake_ice_windows import METRICS, MONTHS, find_analogues
from stage_satellite_lake_ice import (
    DIRECTORY as PARENT_LAYER, MODES, ROOT, UNSCORED, features, file_hash, input_receipt,
    load, north_mask, relocate, render_lake_colors, source_layers, verified, write_json,
)

LAYER = "satellite_lake_ice_windows"
COLORS = ("#e5e3d2", "#a9c5b0", "#70a9aa", "#447f97", "#375875")
BINS = {"any_ice": (15, 30, 50, 70), "complete_ice": (2, 4, 6, 8)}
NOTE = (
    "Mean days in first-to-last spans at the 12 closest Earth lakes in the LI-CCR satellite record. "
    "Matching uses shoreline air temperature and lake area. The first span uses the 10% ice threshold "
    "and the complete span uses the 90% threshold. Ice-free winters contribute zero to both. "
    "Days within each span can include interruptions. Gray indicates lakes outside the Earth reference range."
)


def bands(metric):
    edges = BINS[metric]
    return [f"Under {edges[0]}", *(f"{a}–under {b}" for a, b in zip(edges, edges[1:])), f"{edges[-1]} or more"]


def layer_options(target, meta, fine, labels, north, support, annual, enabled):
    options = []
    for index, (key, title) in enumerate(METRICS.items()):
        if key not in enabled:
            continue
        shades = np.searchsorted(BINS[key], annual[:, index], side="right")
        paints = [COLORS[i] if valid else UNSCORED for i, valid in zip(shades, support)]
        render_lake_colors(target / f"{key}.webp", meta, fine["land"], fine["lake"], labels, north, paints)
        items = [dict(color=c, label=f"{tag} days") for c, tag in zip(COLORS, bands(key))]
        items.extend([
            dict(color=UNSCORED, label="Outside Earth reference range"),
            dict(color="#544753", label="Dashed outline · former steppe target"),
            dict(color="#a3bdcc", label="Generated rivers"),
        ])
        options.append(dict(value=key, label=title, file=f"{LAYER}/{key}.webp", items=items, note=NOTE,
                            caption="Mean Earth satellite ice span in days per winter"))
    first = options[0]
    return dict(id=LAYER, label="Satellite lake ice duration", group="Foraging", kind="categories",
                file=first["file"], items=first["items"], note=NOTE, download=f"{LAYER}/ice_spans.csv",
                variants=dict(label="Satellite ice measure", default=first["value"], options=options))


def publish_table(target, rows, ratios, monthly, annual_enabled, monthly_enabled):
    names = ("lake_id", "area_km2", "share_in_former_steppe_target", "coldest_month_c", "warmest_month_c")
    header = [*names, "distance_over_reference_range", "inside_reference_range"]
    support = ratios <= 1.
    values = [*[rows[k] for k in names], ratios, support]
    for index, metric in enumerate(METRICS):
        if metric in annual_enabled:
            header.append(f"analogue_{metric}_mean_days")
            values.append(np.where(support, monthly[:, index, :].sum(1), np.nan))
        if metric in monthly_enabled and metric in annual_enabled:
            header += [f"analogue_{metric}_earth_{m.lower()}_days" for m in MONTHS]
            values.extend(np.where(support[:, None], monthly[:, index, :], np.nan).T)
    np.savetxt(target / "ice_spans.csv", np.column_stack(values), delimiter=",", comments="",
               header=",".join(header), fmt=("%d", *(["%.9g"] * (len(header) - 1))))


def summarize(rows, monthly, support, annual_enabled, monthly_enabled):
    targets = rows["share_in_former_steppe_target"]
    summary = {}
    for region, share in (("Former steppe target", targets), ("Other water", 1. - targets)):
        weight = rows["area_km2"] * share
        valid = support & (weight > 0)
        record = dict(lakes=int(np.sum(weight > 0)), covered_lakes=int(valid.sum()),
                      lake_area_km2=float(weight.sum()), covered_km2=float(weight[valid].sum()))
        if valid.any():
            estimate = np.average(monthly[valid], axis=0, weights=weight[valid])
            record["annual_analogue_days"] = {metric: float(row.sum()) for metric, row in zip(METRICS, estimate)
                                             if metric in annual_enabled}
            record["earth_calendar_analogue_days"] = {metric: row.tolist() for metric, row in zip(METRICS, estimate)
                                                       if metric in annual_enabled and metric in monthly_enabled}
        summary[region] = record
    return summary


def build(stage, output, earth):
    data, meta, previous = input_receipt(stage)
    parent = stage / "satellite_lake_ice_receipt.json"
    old = load(parent)
    if old["atlas_sha256"] != previous["combined_atlas_sha256"] or old["river_network"] != previous["generated_river_network"]:
        raise ValueError("Use the paired satellite lake ice stage")
    bench = load(earth)
    if not bench["passed"]["annual"]:
        raise ValueError("No annual duration measure passed geographic validation")
    with np.load(verified(earth.with_suffix(".npz"), bench["reference_sha256"]), allow_pickle=False) as g:
        reference, observed = g["features"], g["monthly"]
    fine = source_layers()
    labels, count = ndi.label(fine["lake"])
    north = north_mask(fine["land"])
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   satellite_ice_receipt_sha256=file_hash(parent), calibration_sha256=file_hash(earth),
                   producer_sha256=file_hash(Path(__file__)), cutoff=bench["coverage_cutoff"],
                   passed=bench["passed"], climates={})
    with TemporaryDirectory(prefix="satellite-ice-windows-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        for mode in MODES:
            relative = Path() if mode == "raw" else Path("corrected")
            selected = meta if mode == "raw" else meta["corrected_climate"]
            path = data / relative / PARENT_LAYER / "coverage.csv"
            rows = np.genfromtxt(verified(path, old["climates"][mode]["atlas_artifacts"]["coverage.csv"]),
                                 delimiter=",", names=True)
            if not np.array_equal(rows["lake_id"], np.arange(1, count + 1)):
                raise ValueError("Satellite comparison sites do not match the atlas lakes")
            extremes = np.column_stack((rows["coldest_month_c"], rows["warmest_month_c"]))
            matched, distance = find_analogues(reference, observed.reshape(-1, 24), features(extremes, rows["area_km2"]))
            monthly = matched.reshape(-1, 2, 12)
            ratios = distance / receipt["cutoff"]
            support = ratios <= 1.
            target = atlas / "data" / relative / LAYER
            target.mkdir()
            annual_enabled, monthly_enabled = (receipt["passed"][k] for k in ("annual", "monthly"))
            layer = layer_options(target, meta, fine, labels, north, support, monthly.sum(2), annual_enabled)
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            publish_table(target, rows, ratios, monthly, annual_enabled, monthly_enabled)
            receipt["climates"][mode] = dict(lakes=count, covered_lakes=int(support.sum()),
                                             areas=summarize(rows, monthly, support, annual_enabled, monthly_enabled),
                                             atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})
        write_json(atlas / "data/atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous[LAYER] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / f"{LAYER}_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / f"{LAYER}_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--earth", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve(), args.earth.resolve())
