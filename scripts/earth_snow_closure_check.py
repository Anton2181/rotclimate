"""Compare observed ice layers and the atlas's one-month closure sensitivity."""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook

from stage_standing_winter_forage import (
    MODES, SNOW_HALF_MM, climate_arrays, file_hash, input_receipt, load,
    north_mask, surface_months, verified, water_year, write_json,
)

SOURCES = {
    "Airport": "f4896423dce33a1530c05fb36b4ff6261f514edd29b8794f0d0442e03d6bc113",
    "IOA": "6eaf98299cbc730710219f04d8abf27315cc7f01d99cc5d4080a192f1c048bd9",
    "LichFen": "622087f92bfadac30941ad7e56c3e590237bc3e79126fb828448a175f5cf18e2",
    "SoundStat": "a1d0f6c5c93d79206b39ab5fbd9980a6c219c90e33e958bdfae964fbe72e1439",
}
CUTOFFS = (25, 50, 75, 100, 125)
GROUPS = ("Matched north", "Matched elsewhere")
ICE_CLASSES = {"fi", "ifil"}


def snow_pits(source):
    visits = []
    for site, checksum in SOURCES.items():
        path = verified(source / f"snowpit_2223_{site}.xlsx", checksum)
        book = load_workbook(path, data_only=True, read_only=True)
        try:
            _, header, *rows = book.active.values
        finally:
            book.close()
        thickness_columns = [i for i, name in enumerate(header) if name == "Layer thickness"]
        for row in rows:
            date = row[header.index("Date")]
            if not isinstance(date, datetime):
                continue
            layers = [(row[i], row[i + 1]) for i in thickness_columns if isinstance(row[i], (int, float))]
            if (len(layers) != row[header.index("Number of layers")]
                    or any(thickness <= 0 or not isinstance(code, str) for thickness, code in layers)):
                raise ValueError(f"Incomplete snow profile in {site} on {date:%Y-%m-%d}")
            # Reconstruct the bulk SWE estimate. Cached spreadsheet SWE cells
            # generally divide density by 20, independent of the profile depth.
            depth_cm = float(sum(thickness for thickness, _ in layers))
            density = row[header.index("Density (kg/m^3)")]
            swe = depth_cm * density / 100 if isinstance(density, (int, float)) else None
            visits.append(dict(site=site, date=date.date().isoformat(), depth_cm=depth_cm,
                               swe_mm=swe, recorded_ice=any(code.lower() in ICE_CLASSES
                                                           for _, code in layers)))
    return visits


def check_atlas(stage):
    data, meta, prior = input_receipt(stage)
    winter_path = stage / "standing_winter_forage_receipt.json"
    winter = load(winter_path)
    link_path = stage / "year_round_town_link_time_receipt.json"
    link = load(link_path)
    matches_path = verified(stage / "matched_town_catchments.json", link["sources_sha256"]["matches"])
    matches = load(matches_path)
    if (prior["combined_atlas_sha256"] != winter["atlas_sha256"]
            or prior["generated_river_network"] != winter["river_network"]
            or prior["standing_winter_forage"] != {k: v["atlas_artifacts"] for k, v in winter["climates"].items()}
            or winter["half_access_snow_water_equivalent_mm"] != SNOW_HALF_MM):
        raise ValueError("Use the paired standing-forage stage and its atlas")

    feed_path = verified(stage / "year_round_fodder_receipt.json", winter["fodder_sha256"])
    book = load(verified(data / "pasture.json", load(feed_path)["pasture_sha256"]))
    results = {}
    for mode in MODES:
        selected = meta if mode == "raw" else meta["corrected_climate"]
        folder = data if mode == "raw" else data / "corrected"
        packet = winter["climates"][mode]
        pasture = book["packets"][mode]
        prior_inputs = pasture["inputs_sha256"]
        prefix = "" if mode == "raw" else "corrected/"
        verified(folder / "atlas.bin", prior_inputs[f"atlases/earth_fit/data/{prefix}atlas.bin"])
        link_grid = stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz"
        with np.load(verified(link_grid, link["climates"][mode]["fields_sha256"]), allow_pickle=False) as view:
            nodes = view["nodes"]
        with np.load(verified(data / pasture["grid"], packet["pasture_grid_sha256"]), allow_pickle=False) as view:
            land = view["land"]
        path = verified(folder / "standing_winter_forage/winter_feed.csv", packet["atlas_artifacts"]["winter_feed.csv"])
        fields = ("row", "column", "months_at_or_above_25_mm_swe", "snow_standing_shortfall_months",
                  "closed_standing_shortfall_months", "mixed_shortfall_months", "closed_mixed_shortfall_months")
        with path.open() as file:
            header = file.readline().strip().split(",")
            table = np.loadtxt(file, delimiter=",", usecols=[header.index(field) for field in fields])
        np.testing.assert_array_equal(table[:, :2], np.argwhere(land))
        temperature, rain, _, _ = surface_months(meta | selected, climate_arrays(folder, selected))
        swe = water_year(temperature[:, land], rain[:, land], np.zeros_like(rain[:, land]))["swe"]
        np.testing.assert_array_equal((swe >= SNOW_HALF_MM).sum(0), table[:, 2])
        maximum = swe.max(axis=0)
        no_closure, closed, mixed, mixed_closed = table[:, 3:].T
        np.testing.assert_allclose(no_closure[maximum < SNOW_HALF_MM], closed[maximum < SNOW_HALF_MM], atol=0)
        np.testing.assert_allclose(mixed[maximum < SNOW_HALF_MM], mixed_closed[maximum < SNOW_HALF_MM], atol=0)
        lo, hi = np.asarray(matches["climates"][mode]["designs"]["same_roster"]["pairs"], int).T
        north = north_mask(land).ravel()
        if not (north[nodes[lo]].all() and (~north[nodes[hi]]).all()):
            raise ValueError("The sensitivity check requires the previous matched roster")
        position = np.full(land.size, -1, int)
        position[np.flatnonzero(land)] = np.arange(land.sum())
        matched = {}
        for group, entries in zip(GROUPS, (lo, hi)):
            p = position[nodes[entries]]
            if (p < 0).any() or not np.isfinite(table[p, 3:]).all():
                raise ValueError("Missing forage calculation at a matched site")
            by_cutoff = []
            for cutoff in CUTOFFS:
                eligible = maximum[p] >= cutoff
                by_cutoff.append(dict(
                    swe_mm=cutoff, sites_exposed=int(eligible.sum()),
                    standing_full=int(np.sum(np.where(eligible, closed[p], no_closure[p]) == 0)),
                    half_cut_full=int(np.sum(np.where(eligible, mixed_closed[p], mixed[p]) == 0)),
                ))
            previous = packet["summary"][group]["scenarios"]
            assert by_cutoff[0]["standing_full"] == previous["closed_standing"]["fully_supplied"]
            assert by_cutoff[0]["half_cut_full"] == previous["closed_mixed"]["fully_supplied"]
            matched[group] = dict(sites=len(p), ordinary_standing_full=int(np.sum(no_closure[p] == 0)),
                                  by_cutoff=by_cutoff)
        results[mode] = matched
    return dict(winter_stage_sha256=file_hash(winter_path), river_network=winter["river_network"], climates=results)


def plot(pits, atlas, path):
    paper, ink, muted = "#f8f3e9", "#263833", "#5d6861"
    blue, rust = "#26797c", "#ad5847"
    fig, axes = plt.subplots(1, 3, figsize=(14.2, 5.4), facecolor=paper)
    fig.subplots_adjust(left=.095, right=.978, top=.73, bottom=.27, wspace=.36)
    fig.text(.095, .909, "How much does the snow cutoff tell us?", fontsize=24, weight="bold", color=ink)
    fig.text(.095, .845, "Finnish field observations and the atlas’s one-month loss of standing grazing",
             fontsize=12, color=muted)
    for ax in axes:
        ax.set_facecolor(paper)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#b5b2a8")
        ax.tick_params(colors=muted, length=0, pad=7)
    obs = axes[0]
    for y, site in enumerate(SOURCES):
        for visit in pits:
            if visit["site"] == site and visit["swe_mm"] is not None:
                obs.scatter(visit["swe_mm"], y, color=rust if visit["recorded_ice"] else blue, s=28,
                            linewidths=.5, edgecolors=paper, zorder=2)
    obs.axvline(SNOW_HALF_MM, color="#8a8174", linestyle="--", linewidth=1)
    obs.text(SNOW_HALF_MM + 3, -.53, "25 mm", va="center", fontsize=8.8, color=muted)
    obs.set(xlim=(0, 205), ylim=(-.8, 3.65), xticks=(0, 50, 100, 150, 200),
            yticks=range(4), yticklabels=("Airport", "IOA", "Lichen fence", "Sounding stn."),
            xlabel="Estimated snow-water equivalent (mm)")
    obs.invert_yaxis()
    obs.set_title("Finnish snow pits", loc="left", color=ink, fontweight="bold")
    for ax, mode in zip(axes[1:], ("corrected", "raw")):
        ax.yaxis.grid(color="#dcd7ca", linewidth=.8)
        for group, color in zip(GROUPS, (rust, blue)):
            record = atlas["climates"][mode][group]
            ax.plot(CUTOFFS, [100 * v["standing_full"] / record["sites"] for v in record["by_cutoff"]],
                    marker="o", color=color, linewidth=2, zorder=2)
        ax.set(xlim=(18, 132), xticks=CUTOFFS, ylim=(0, 105), yticks=(0, 25, 50, 75, 100),
               yticklabels=("0%", "25%", "50%", "75%", "100%"), xlabel="Closure cutoff (mm)")
        ax.set_title("Corrected climate" if mode == "corrected" else "Original climate",
                     loc="left", color=ink, fontweight="bold")
    fig.text(.095, .137, "●  Recorded ice layer", color=rust, fontsize=10)
    fig.text(.095, .089, "●  No ice layer recorded", color=blue, fontsize=10)
    fig.text(.418, .137, "●  Matched north", color=rust, fontsize=10)
    fig.text(.573, .137, "●  Matched elsewhere", color=blue, fontsize=10)
    fig.text(.418, .089, "Share of matched sites meeting the full intake year-round on standing forage, with no hay.",
             color=muted, fontsize=9.5)
    fig.savefig(path, dpi=150, facecolor=paper)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pits, atlas = snow_pits(args.source), check_atlas(args.stage)
    args.out.mkdir(parents=True, exist_ok=True)
    write_json(args.out / "snow_closure_check.json", dict(
        earth=dict(record="https://fmi.b2share.csc.fi/records/5zdtc-14y17",
                   sources_sha256=SOURCES, ice_classes=sorted(ICE_CLASSES), visits=pits),
        atlas=atlas, producer_sha256=file_hash(Path(__file__)),
    ))
    plot(pits, atlas, args.out / "snow_closure_check.png")
