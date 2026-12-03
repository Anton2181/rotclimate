"""Compare winter grazing and cut-hay storage on the matched pasture grid."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from add_corrected_climate import relocate
from harvest.export import climate_arrays, surface_months
from harvest.standing_fodder import winter_feed
from local_benchmark_protocol import file_hash, write_json
from polity.seasons import water_year
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load
from stage_seasonal_town_cereal import verified
from stage_town_catchments import REGIONS, north_mask
from stage_year_round_fodder import LOSS, source_forage

DIRECTORY = "standing_winter_forage"
LAYER = DIRECTORY
HAY_DAYS = 90
SNOW_HALF_MM = 25.
STANDING_RETENTION = .73 ** .25
SCENARIOS = {
    "open_standing": ("Standing forage, open access", 0., "open"),
    "snow_standing": ("Standing forage, snow limited", 0., "snow"),
    "mixed": ("Half cut for hay, half left standing", .5, "snow"),
    "hay": ("All surplus cut for hay", 1., "open"),
    "closed_standing": ("Standing forage, one snow month closed", 0., "closure"),
    "closed_mixed": ("Half cut for hay, one snow month closed", .5, "closure"),
}
COLORS = ("#277972", "#b8b178", "#db9963", "#ba6659", "#885163")
LABELS = ("0 months", "1–2 months", "3–4 months", "5–6 months", "7–12 months")
NOTE = (
    "Colors show months when the fixed dry-matter intake falls short. The test herd would consume half the "
    "annual local usable growth. Fresh growth goes to immediate needs before surplus is split once between "
    "standing forage and hay. Each month animals graze accessible standing feed before withdrawing hay. "
    "Where snow limits grazing, 25 mm of snow-water equivalent halves access to standing feed in the scenario. "
    "The closure stress test blocks standing grazing in the snowiest bin if it reaches at least 25 mm. "
    "It does not estimate icing frequency. A full hay store holds 90 days of mean annual growth. The year "
    "repeats. This is a feed-mass test without feed quality, harvest labor or animal movement."
)


def validated_stage(stage):
    _, meta, previous = input_receipt(stage)
    feed_path = stage / "year_round_fodder_receipt.json"
    feed = load(feed_path)
    link = load(stage / "year_round_town_link_time_receipt.json")
    match_path = stage / "matched_town_catchments.json"
    matches = load(match_path)
    if (previous["combined_atlas_sha256"] != feed["atlas_sha256"]
            or previous["generated_river_network"] != feed["river_network"]
            or link["sources_sha256"]["matches"] != file_hash(match_path)
            or feed["storage_loss_fraction_per_year"] != LOSS):
        raise ValueError("Use the paired year-round fodder stage and its town comparisons")
    return meta, previous, feed, link, matches, feed_path


def compute(annual, supply, resolved, access_fields, spec):
    useful = (annual > 0) & resolved
    growth = supply[:, useful] / annual[useful]
    demand = np.full(growth.shape, spec["test_demand_fraction_of_annual_supply"] / 12.)
    capacity = HAY_DAYS / spec["year_days"]
    results = {}
    for key, (_, cut, access_kind) in SCENARIOS.items():
        access = 1. if access_kind == "open" else access_fields[access_kind][:, useful]
        year = winter_feed(growth, demand, access, cut_fraction=cut, hay_capacity=capacity,
                           standing_retention=STANDING_RETENTION, annual_hay_loss=LOSS)
        if (np.any(year.unmet < -1e-10) or np.any(year.hay < -1e-10)
                or np.any(np.abs(year.standing_start - year.standing_end) > 1e-8)):
            raise ValueError(f"{key} did not close its feed balance")
        np.testing.assert_allclose(year.fresh + year.standing + year.hay + year.unmet, demand,
                                   rtol=2e-12, atol=1e-10)
        output = {}
        for field, selected in {
            "shortfall_months": np.sum(year.unmet > 1e-8, axis=0),
            "intake_fraction": 1. - year.unmet.sum(0) / demand.sum(0),
            "standing_fraction": year.standing.sum(0) / demand.sum(0),
            "hay_fraction": year.hay.sum(0) / demand.sum(0),
        }.items():
            values = np.full(annual.shape, np.nan)
            values[useful] = selected
            output[field] = values
        results[key] = output
    if np.any(results["open_standing"]["intake_fraction"][useful] + 1e-8
              < results["snow_standing"]["intake_fraction"][useful]):
        raise ValueError("Reduced standing access cannot increase annual feed from the field")
    if np.any(results["snow_standing"]["intake_fraction"][useful] + 1e-8
              < results["closed_standing"]["intake_fraction"][useful]):
        raise ValueError("A closed snow month cannot increase annual feed from the field")
    return results


def statistics(results, snow, land, region, nodes, matches):
    positions = np.full(land.size, -1, int)
    positions[np.flatnonzero(land)] = np.arange(land.sum())
    a, b = np.asarray(matches["pairs"], int).reshape(-1, 2).T
    if np.any(positions[nodes] < 0) or not (region.ravel()[nodes[a]].all() and (~region.ravel()[nodes[b]]).all()):
        raise ValueError("The pasture grid must match the earlier town pairs")
    groups = {REGIONS[0]: np.flatnonzero(region[land]), REGIONS[1]: np.flatnonzero(~region[land]),
              "Matched north": positions[nodes[a]], "Matched elsewhere": positions[nodes[b]]}
    summary = {}
    for name, group in groups.items():
        variants = {}
        for key, case in results.items():
            short = case["shortfall_months"][group]
            valid = np.isfinite(short)
            variants[key] = dict(scored=int(valid.sum()), fully_supplied=int(np.sum(short == 0)),
                                 **{f"median_{field}": float(np.median(v[group][valid])) if valid.any() else None
                                    for field, v in case.items()})
        summary[name] = dict(entries=len(group), median_months_at_or_above_25_mm_swe=float(np.median(snow[group])),
                             scenarios=variants)
    return summary


def maps(target, land, north, elevation, meta, results):
    rgb, land_up, size = background(land, elevation, meta)
    edge = ndi.binary_dilation(outline(north, land_up, size)) & land_up
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    shades = np.array([tuple(bytes.fromhex(c[1:])) for c in (*COLORS, "#b9b5b4")]) / 255.
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#b9b5b4", label="Undefined feed scenario"),
        dict(color="#534858", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    options = []
    for key, scenario in results.items():
        short = scenario["shortfall_months"]
        classes = np.searchsorted((1, 3, 5, 7), short, side="right")
        classes[~np.isfinite(short)] = len(COLORS)
        codes = np.full(land.shape, len(COLORS), np.uint8)
        codes[land] = classes
        full = np.asarray(Image.fromarray(codes).resize(size, Image.Resampling.NEAREST))
        painted = rgb.copy()
        painted[land_up] = .18 * painted[land_up] + .82 * shades[full[land_up]]
        image = Image.fromarray(np.rint(painted * 255).astype(np.uint8))
        draw = ImageDraw.Draw(image)
        for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
            draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
        draw.point(list(zip(x[dash], y[dash])), fill="#534858")
        image.save(target / f"{key}.webp", lossless=True)
        options.append(dict(value=key, label=SCENARIOS[key][0], file=f"{DIRECTORY}/{key}.webp",
                            items=items, note=NOTE, caption="Monthly dry-matter shortfall at the fixed reference intake"))
    default = options[1]
    return dict(id=LAYER, label="Standing winter forage and hay", group="Livelihoods", kind="categories",
                file=default["file"], items=items, note=NOTE, download=f"{DIRECTORY}/winter_feed.csv",
                variants=dict(label="Forage handling", default=default["value"], options=options))


def publish(stage, data, mode, meta, book, feed, link, matches):
    selected = meta if mode == "raw" else meta["corrected_climate"]
    folder = data if mode == "raw" else data / "corrected"
    land, annual, resolved, supply, elevation, source = source_forage(data, folder, meta, selected, book, mode)
    temperature, rain, _, _ = surface_months(meta | selected, climate_arrays(folder, selected))
    temp, precip = temperature[:, land], rain[:, land]
    # The inherited snow recurrence depends on temperature and precipitation.
    # Soil evapotranspiration affects the other water-budget terms, not SWE.
    swe = water_year(temp, precip, np.zeros_like(temp))["swe"]
    access = 1. / (1. + swe / SNOW_HALF_MM)
    snow = (swe >= SNOW_HALF_MM).sum(0)
    closure = access.copy()
    closed_cells = np.flatnonzero(snow > 0)
    closed_month = np.argmax(swe[:, closed_cells], axis=0)
    closure[closed_month, closed_cells] = 0.
    results = compute(annual, supply, resolved, {"snow": access, "closure": closure}, book["specification"])
    hay_reference = verified(folder / "year_round_fodder/fodder.csv", feed["climates"][mode]["atlas_artifacts"]["fodder.csv"])
    earlier = np.loadtxt(hay_reference, delimiter=",", skiprows=1, usecols=(0, 1, 6))
    np.testing.assert_array_equal(earlier[:, :2], np.argwhere(land))
    target_demand = book["specification"]["test_demand_fraction_of_annual_supply"]
    away_from_boundary = np.isfinite(earlier[:, 2]) & (np.abs(earlier[:, 2] - target_demand) > 1e-6)
    np.testing.assert_array_equal(results["hay"]["shortfall_months"][away_from_boundary] == 0,
                                  earlier[away_from_boundary, 2] > target_demand)
    north = north_mask(land)
    link_path = stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz"
    with np.load(verified(link_path, link["climates"][mode]["fields_sha256"]), allow_pickle=False) as g:
        np.testing.assert_array_equal(north & g["land"], g["north"])
        nodes = g["nodes"]
    summary = statistics(results, snow, land, north, nodes, matches["climates"][mode]["designs"]["same_roster"])
    target = folder / DIRECTORY
    target.mkdir()
    columns = [(f"{case}_{field}", v) for case, vals in results.items() for field, v in vals.items()]
    header = ["row", "column", "former_steppe_target", "months_at_or_above_25_mm_swe",
              "annual_usable_dm_kg_km2", *(key for key, _ in columns)]
    table = np.column_stack((*np.nonzero(land), north[land], snow, annual, *(v for _, v in columns)))
    np.savetxt(target / "winter_feed.csv", table, delimiter=",",
               fmt=("%d", "%d", "%d", "%d", "%.5f", *(["%.8f"] * len(columns))),
               header=",".join(header), comments="")
    layer = maps(target, land, north, elevation, meta, results)
    return (relocate(layer) if mode == "corrected" else layer), dict(
        pasture_grid_sha256=file_hash(source), land_cells=int(land.sum()), summary=summary,
        hay_only_reference_sha256=file_hash(hay_reference), checked_hay_reference_cells=int(away_from_boundary.sum()),
        atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})


def build(stage, output):
    meta, previous, feed, link, matches, feed_path = validated_stage(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pasture_path = stage / "atlases/earth_fit/data/pasture.json"
    book = load(verified(pasture_path, feed["pasture_sha256"]))
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   fodder_sha256=file_hash(feed_path), producer_sha256=file_hash(Path(__file__)),
                   solver_sha256=file_hash(ROOT / "harvest/standing_fodder.py"), hay_loss_fraction_year=LOSS,
                   hay_store_days_mean_growth=HAY_DAYS, monthly_standing_retention=STANDING_RETENTION,
                   half_access_snow_water_equivalent_mm=SNOW_HALF_MM,
                   reference_demand_fraction=book["specification"]["test_demand_fraction_of_annual_supply"],
                   closure="First month at maximum end-of-bin SWE when the maximum is at least 25 mm",
                   cut_shares={k: v[1] for k, v in SCENARIOS.items()}, climates={})
    with TemporaryDirectory(prefix="standing-fodder-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        for mode in MODES:
            layer, result = publish(stage, data, mode, meta, book, feed, link, matches)
            selected = meta if mode == "raw" else meta["corrected_climate"]
            selected["layers"].append(layer)
            receipt["climates"][mode] = result
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["standing_winter_forage"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "standing_winter_forage_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "standing_winter_forage_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve())
