"""Compare archived Earth freshwater access with a terrain-only river network."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rotclimate.routing import NB, _accumulate, _flood

PLAN = Path("calibration/roman_benchmark_20261117/generated_river_access.json")
NETWORKS = ("reference", "generated", "combined")
LABELS = {"rome": "Roman towns", "han": "Han administrative seats"}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def distance(mask, cell_km):
    if not mask.any():
        raise ValueError("A channel mask must cover at least one cell")
    return ndi.distance_transform_edt(~mask) * cell_km


def networks(data):
    cell_km = float(data["cell_km"])
    land = data["land"]
    reference = data["water_km"] == 0
    assert reference.any() and np.all(land[reference]) and np.isfinite(data["elev"][land]).all()
    np.testing.assert_array_equal(distance(reference, cell_km), data["water_km"])

    receiver, order = _flood(data["elev"], land, NB)
    area = np.where(land, cell_km**2, 0).ravel()
    upstream = _accumulate(order, receiver, area)
    outlet = (receiver < 0) & land.ravel()
    np.testing.assert_allclose(upstream[outlet].sum(), area.sum(), rtol=0, atol=1e-8)
    candidates = np.flatnonzero(receiver >= 0)
    ranked = candidates[np.lexsort((candidates, -upstream[candidates]))]
    reference_n = int(reference.sum())
    generated = np.zeros(land.size, bool)
    generated[ranked[:reference_n]] = True
    combined = reference.ravel().copy()
    increment = round(.4 * reference_n)
    novel = ranked[~combined[ranked]]
    combined[novel[:increment]] = True
    assert generated.sum() == reference_n
    assert combined.sum() == reference_n + increment
    return dict(reference=reference, generated=generated.reshape(land.shape), combined=combined.reshape(land.shape))


def blocked_percentile(values, support, sites, block):
    """Compare closeness with support in the same block, giving ties half credit."""
    percentiles = []
    for label in np.unique(block.ravel()[sites]):
        available = np.sort(values[support & (block == label)])
        query = values.ravel()[sites[block.ravel()[sites] == label]]
        left = np.searchsorted(available, query, side="left")
        right = np.searchsorted(available, query, side="right")
        percentiles.extend(1 - (left + right) / (2 * available.size))
    return float(np.mean(percentiles))


def analyse(pool, data):
    land = data["land"]
    cell_km = float(data["cell_km"])
    masks = networks(data)
    distances = {name: distance(mask, cell_km) for name, mask in masks.items()}
    assert np.all(distances["combined"] <= distances["reference"])
    h, w = land.shape
    row, col = np.indices(land.shape)
    margin = np.minimum.reduce([row, col, h - 1 - row, w - 1 - col]) * cell_km
    interior = land & (margin >= 90)
    support = interior & data["allowed"]
    wide = round(99 / cell_km)
    assert wide * cell_km == 99
    block = (row // wide) * ((w + wide - 1) // wide) + (col // wide)
    assert len(np.unique(data["real"])) == len(data["real"])
    geo = dict(
        pool=pool, cell_km=cell_km, land_cells=int(land.sum()),
        channel_cells={name: int(mask.sum()) for name, mask in masks.items()},
        interior_reference_cells=int((masks["reference"] & interior).sum()),
        generated_near_reference_share=float((distances["reference"][masks["generated"] & interior] <= cell_km).mean()),
        reference_near_generated_share=float((distances["generated"][masks["reference"] & interior] <= cell_km).mean()),
        exact_overlap_cells=int((masks["reference"] & masks["generated"] & interior).sum()),
        sites_inside_allowed_land=int(data["allowed"].ravel()[data["real"]].sum()),
    )
    rows = []
    for cohort, eligible in (("all", support), ("dry", support & (data["aridity"] < .35))):
        sites = data["real"][eligible.ravel()[data["real"]]]
        if sites.size == 0:
            raise ValueError(f"No recorded site support for {pool}/{cohort}")
        for network in NETWORKS:
            dist = distances[network]
            at_sites = dist.ravel()[sites]
            rows.append(dict(
                pool=pool, cohort=cohort, network=network, sites=int(sites.size), background=int(eligible.sum()),
                blocks_with_sites=int(np.unique(block.ravel()[sites]).size),
                site_median_distance_km=float(np.median(at_sites)),
                land_median_distance_km=float(np.median(dist[eligible])),
                site_share_within_40km=float((at_sites <= 40).mean()),
                land_share_within_40km=float((dist[eligible] <= 40).mean()),
                mean_site_closeness_percentile=blocked_percentile(dist, eligible, sites, block),
            ))
    difference = np.where(support, distances["reference"] - distances["combined"], np.nan)
    return geo, rows, difference


def render(path, differences, scores):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    fig, axes = plt.subplots(2, 2, figsize=(11, 6.6), width_ratios=(1.15, 1),
                             layout="constrained")
    for (pool, difference), (map_ax, score_ax) in zip(differences.items(), axes):
        im = map_ax.imshow(difference, cmap="Blues", vmin=0, vmax=60)
        map_ax.set_title(LABELS[pool])
        map_ax.set_axis_off()
        fig.colorbar(im, ax=map_ax, shrink=.8, extend="max", label="km closer to a channel")
        arid = [r for r in scores if r["pool"] == pool and r["cohort"] == "dry"]
        positions = np.arange(len(arid))
        score_ax.barh(positions+.17, [r["site_share_within_40km"] for r in arid], height=.3,
                      color="#236185", label="Recorded sites")
        score_ax.barh(positions-.17, [r["land_share_within_40km"] for r in arid], height=.3,
                      color="#a6b3bd", label="Eligible land")
        score_ax.set(yticks=positions, yticklabels=["Reference", "Generated", "Combined"], xlim=(0, 1),
                     xlabel="Share of dry locations within 40 km")
        score_ax.xaxis.set_major_formatter(PercentFormatter(1))
        score_ax.invert_yaxis()
        score_ax.spines[["top", "right"]].set_visible(False)
    axes[0, 1].legend(loc="lower right", frameon=False, fontsize=9)
    fig.suptitle("How added river channels change freshwater access on Earth", fontsize=15)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def run(evidence, out):
    declaration = subprocess.check_output(["git", "show", f"HEAD:{PLAN}"], cwd=ROOT)
    if declaration != (ROOT / PLAN).read_bytes():
        raise ValueError("Commit the experiment declaration before scoring")
    plan = json.loads(declaration)
    diagnostics, scores, differences = [], [], {}
    for pool, expected in plan["pools"].items():
        path = evidence / plan["input_root"] / f"{pool}_inputs.npz"
        if sha(path) != expected:
            raise ValueError(f"Unexpected Earth packet identity: {path}")
        with np.load(path, allow_pickle=False) as archive:
            data = {field: archive[field] for field in ("cell_km", "land", "water_km", "elev", "allowed", "aridity", "real")}
        geo, rows, differences[pool] = analyse(pool, data)
        diagnostics.append(geo)
        scores.extend(rows)
    out.mkdir(parents=True, exist_ok=False)
    with (out / "scores.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(scores[0]))
        writer.writeheader()
        writer.writerows(scores)
    render(out / "earth_river_access.png", differences, scores)
    result = dict(status="exposed_Earth_terrain_only_access_comparison",
                  protocol_sha256=sha(ROOT / PLAN), producer_sha256=sha(Path(__file__)),
                  routing_sha256=sha(ROOT / "rotclimate/routing.py"), inputs_sha256=plan["pools"],
                  files_sha256={name: sha(out / name) for name in ("scores.csv", "earth_river_access.png")},
                  diagnostics=diagnostics, scores=scores)
    (out / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.evidence_root, args.out)
