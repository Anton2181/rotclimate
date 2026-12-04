"""Replay the frozen ORBIS and HydroRIVERS discharge-coverage comparison."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from scipy.spatial import cKDTree
import shapefile

ROOT = Path(__file__).resolve().parents[1]
PLAN = Path("calibration/river_route_coverage_20261203/plan.json")
EARTH_RADIUS_KM = 6371.0088
COHORTS = ("Nile", "North of 40° N", "Other Mediterranean / Near East")
sys.path.insert(0, str(ROOT))
from polity.earth import orbis_edges


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unit_vectors(points):
    lon, lat = np.radians(points).T
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def sample_line(points, max_km):
    """Partition each source segment and carry its length with its samples."""
    xyz = unit_vectors(points)
    chord = np.linalg.norm(np.diff(xyz, axis=0), axis=1)
    length = 2 * EARTH_RADIUS_KM * np.arcsin(np.minimum(chord / 2, 1))
    keep = length > 0
    length = length[keep]
    count = np.ceil(length / max_km).astype(int)
    subdivisions = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    fraction = (subdivisions + .5) / np.repeat(count, count)
    midpoints = np.repeat(points[:-1][keep], count, axis=0)
    midpoints += fraction[:, None] * np.repeat(np.diff(points, axis=0)[keep], count, axis=0)
    return midpoints, np.repeat(length / count, count)


def in_box(points, box):
    return ((points >= box[:2]) & (points <= box[2:])).all(axis=1)


def route_samples(cache, plan):
    sites, edges = orbis_edges(cache)
    routes, sample_points, sample_weights = [], [], []
    upstream = [edge for edge in edges if edge["kind"] == "upstream" and edge["days"] > 0]
    for edge in upstream:
        points, weights = sample_line(np.asarray(edge["line"], float)[:, ::-1], plan["route_sample_max_km"])
        keep = in_box(points, plan["window_lonlat"])
        if not keep.any():
            continue
        points, weights = points[keep], weights[keep]
        lon, lat = np.average(points, weights=weights, axis=0)
        if 24 <= lat <= 31.6 and 29 <= lon <= 33.5:
            cohort = COHORTS[0]
        elif lat >= 40:
            cohort = COHORTS[1]
        else:
            cohort = COHORTS[2]
        routes.append(dict(source_id=edge["source"], target_id=edge["target"],
                           source=sites.get(edge["source"], {}).get("name", ""),
                           target=sites.get(edge["target"], {}).get("name", ""),
                           cohort=cohort, in_window_km=float(weights.sum()), samples=len(points)))
        sample_points.append(points)
        sample_weights.append(weights)
    return routes, np.concatenate(sample_points), np.concatenate(sample_weights), len(upstream)


def channel_samples(cache, plan):
    points, weights, discharges = [], [], []
    pad = plan["hydrography_search_pad_degrees"]
    search_bounds = np.asarray(plan["window_lonlat"]) + [-pad, -pad, pad, pad]
    cutoff = min(plan["discharge_thresholds_m3s"])
    reach_count = 0
    with tempfile.TemporaryDirectory(prefix="river-route-coverage-") as tmp:
        for region in ("europe", "africa", "asia"):
            with zipfile.ZipFile(cache / f"{region}.source") as archive:
                files = [member for member in archive.namelist()
                         if Path(member).suffix in (".shp", ".shx", ".dbf")]
                for member in files:
                    archive.extract(member, tmp)
            (shp,) = [member for member in files if member.endswith(".shp")]
            with shapefile.Reader(str(Path(tmp) / shp)) as reader:
                for reach in reader.iterShapeRecords(fields=["DIS_AV_CMS"], bbox=tuple(search_bounds)):
                    discharge = reach.record["DIS_AV_CMS"]
                    if discharge is None or not np.isfinite(discharge) or discharge < cutoff:
                        continue
                    reach_count += 1
                    coords = np.asarray(reach.shape.points, float)
                    for part in np.split(coords, reach.shape.parts[1:]):
                        locations, lengths = sample_line(part, plan["channel_sample_max_km"])
                        keep = in_box(locations, search_bounds)
                        points.append(locations[keep])
                        weights.append(lengths[keep])
                        discharges.append(np.full(keep.sum(), discharge))
    return np.concatenate(points), np.concatenate(weights), np.concatenate(discharges), reach_count


def metrics(routes, route_weights, supported):
    splits = np.cumsum([row["samples"] for row in routes])[:-1]
    covered = np.split(route_weights * supported, splits)
    rows = [dict(route, covered_km=float(km.sum()),
                 covered_share=float(km.sum() / route["in_window_km"]),
                 fully_covered=bool(match.all()))
            for route, km, match in zip(routes, covered, np.split(supported, splits))]
    summary = []
    for cohort in ("All routes", *COHORTS):
        selected = rows if cohort == "All routes" else [row for row in rows if row["cohort"] == cohort]
        total_km = sum(row["in_window_km"] for row in selected)
        total_covered_km = sum(row["covered_km"] for row in selected)
        summary.append(dict(cohort=cohort, routes=len(selected), route_km=total_km,
                            covered_km=total_covered_km,
                            length_weighted_coverage=total_covered_km / total_km if selected else None,
                            edge_equal_coverage=float(np.mean([row["covered_share"] for row in selected])) if selected else None,
                            fully_covered_routes=sum(row["fully_covered"] for row in selected)))
    return rows, summary


def compare(cache, plan):
    routes, route_points, route_weights, upstream = route_samples(cache, plan)
    channel_points, channel_weights, discharge, reaches = channel_samples(cache, plan)
    route_xyz = unit_vectors(route_points)
    channel_xyz = unit_vectors(channel_points)
    in_window = in_box(channel_points, plan["window_lonlat"])
    base_length = float(channel_weights[in_window].sum())
    report, per_route = [], []
    last_distance = np.zeros(len(route_points))
    for threshold in plan["discharge_thresholds_m3s"]:
        channels = discharge >= threshold
        if not channels.any():
            raise ValueError(f"No HydroRIVERS channels at threshold {threshold}")
        distance, _ = cKDTree(channel_xyz[channels]).query(route_xyz)
        if np.any(distance + 1e-14 < last_distance):
            raise ValueError("Nearest distance fell after removing channels")
        last_distance = distance
        length = float(channel_weights[channels & in_window].sum())
        for pixels in plan["distance_tolerance_source_pixels"]:
            tolerance_km = pixels * plan["source_pixel_km"]
            limit = 2 * np.sin(tolerance_km / (2 * EARTH_RADIUS_KM))
            supported = distance <= limit
            if (threshold == plan["inherited_threshold_m3s"]
                    and pixels == plan["primary_distance_tolerance_source_pixels"]):
                mapped_support = supported
            metadata = dict(discharge_m3s=threshold, tolerance_km=tolerance_km)
            rows, summary = metrics(routes, route_weights, supported)
            per_route.extend(dict(metadata, **row) for row in rows)
            report.extend(dict(metadata, inventory_km=length, inventory_share=length / base_length, **row)
                          for row in summary)
    return report, per_route, route_points, mapped_support, dict(
        upstream_source_edges=upstream, upstream_edges_intersecting_window=len(routes),
        edges_with_unnamed_endpoint=sum(not (route["source"] and route["target"]) for route in routes),
        sampled_route_km=float(route_weights.sum()), qualifying_reaches_intersecting_search_box=reaches)


def render(path, cache, plan, points, support, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.ticker import FixedLocator, NullLocator, PercentFormatter, ScalarFormatter

    fig = plt.figure(figsize=(12.5, 6), layout="constrained")
    layout = fig.add_gridspec(2, 2, width_ratios=(1.65, 1), height_ratios=(1.35, 1))
    map_ax = fig.add_subplot(layout[:, 0])
    curve_ax, cohort_ax = fig.add_subplot(layout[0, 1]), fig.add_subplot(layout[1, 1])
    west, south, east, north = plan["window_lonlat"]
    basin_blue, gap_orange = "#13646b", "#bb5124"
    map_ax.set_facecolor("#edf4f7")
    land = []
    with shapefile.Reader(str(cache / "ne_10m_land.zip")) as reader:
        for shape in reader.iterShapes(bbox=(west, south, east, north)):
            land.extend(np.split(np.asarray(shape.points), shape.parts[1:]))
    map_ax.add_collection(PolyCollection(land, facecolor="#e7e5d8", edgecolor="#b6baae", linewidth=.3))
    for eligible, color, label in ((support, basin_blue, "Within matching distance"),
                                   (~support, gap_orange, "Outside matching distance")):
        map_ax.scatter(*points[eligible].T, s=4, c=color, linewidths=0, label=label, zorder=3)
    threshold = plan["inherited_threshold_m3s"]
    tolerance = plan["source_pixel_km"] * plan["primary_distance_tolerance_source_pixels"]
    map_ax.set(xlim=(west, east), ylim=(south, north),
               title=f"ORBIS routes near channels ≥{threshold} m³/s")
    map_ax.set_aspect(1 / np.cos(np.radians((south + north) / 2)))
    map_ax.set_xticks(range(-10, 46, 10), [f"{abs(x)}° W" if x < 0 else f"{x}° E" for x in range(-10, 46, 10)])
    map_ax.set_yticks(range(25, 56, 10), [f"{y}° N" for y in range(25, 56, 10)])
    map_ax.legend(loc="lower left", frameon=True, title=f"Within {tolerance:.2f} km of a channel")
    rows = [r for r in summary if r["cohort"] == "All routes" and r["tolerance_km"] == tolerance]
    cutoffs = [r["discharge_m3s"] for r in rows]
    curve_ax.plot(cutoffs, [r["length_weighted_coverage"] for r in rows], color=basin_blue,
                  marker="o", label="ORBIS route length covered")
    curve_ax.plot(cutoffs, [r["inventory_share"] for r in rows], color="#535a76",
                  marker="s", linestyle="--", label="HydroRIVERS length vs ≥15 m³/s")
    curve_ax.axvline(threshold, color=".7", linewidth=.8, zorder=0)
    curve_ax.set(xscale="log", ylim=(0, 1.05), xlabel="Mean discharge cutoff (m³/s)")
    curve_ax.xaxis.set_major_locator(FixedLocator(cutoffs))
    curve_ax.xaxis.set_major_formatter(ScalarFormatter())
    curve_ax.xaxis.set_minor_locator(NullLocator())
    curve_ax.legend(loc="lower left", frameon=False, fontsize=9)
    regions = [r for r in summary if r["cohort"] in COHORTS and r["discharge_m3s"] == threshold
               and r["tolerance_km"] == tolerance and r["routes"] > 0]
    y = np.arange(len(regions))
    shares = [r["length_weighted_coverage"] for r in regions]
    cohort_ax.barh(y, shares, color=basin_blue, height=.54)
    cohort_ax.set(yticks=y, yticklabels=[f'{r["cohort"]}\n{r["routes"]} edges' for r in regions],
                  xlim=(0, 1.07), title=f"Route coverage at {threshold} m³/s")
    cohort_ax.invert_yaxis()
    cohort_ax.bar_label(cohort_ax.containers[0], labels=[f"{v:.0%}" for v in shares], padding=3)
    for ax, axis in ((curve_ax, "y"), (cohort_ax, "x")):
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis=axis, color=".90")
        getattr(ax, f"{axis}axis").set_major_formatter(PercentFormatter(1))
    fig.suptitle("How mean discharge cutoffs cover modeled Roman river routes", fontsize=17, weight="bold")
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(cache, out):
    frozen = subprocess.check_output(["git", "show", f"HEAD:{PLAN}"], cwd=ROOT)
    if frozen != (ROOT / PLAN).read_bytes():
        raise ValueError("The published protocol and the working copy differ")
    plan = json.loads(frozen)
    for file, source in plan["sources"].items():
        if sha(cache / file) != source["sha256"]:
            raise ValueError(f"Unexpected Earth input identity for {file}")
    summary, routes, points, support, counts = compare(cache, plan)
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out / "coverage.csv", summary)
    write_csv(out / "routes.csv", routes)
    render(out / "earth_river_route_coverage.png", cache, plan, points, support, summary)
    receipt = dict(status=plan["status"], protocol_sha256=sha(ROOT / PLAN),
                   producer_sha256=sha(Path(__file__)), orbis_reader_sha256=sha(ROOT / "polity/earth.py"),
                   sources=plan["sources"], counts=counts, interpretation_limits=plan["limits"],
                   file_sha256={path.name: sha(path) for path in sorted(out.iterdir())})
    (out / "audit.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.source_cache, args.out)
