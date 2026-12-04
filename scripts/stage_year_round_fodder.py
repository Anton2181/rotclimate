"""Measure year-round use of the staged pasture supply under finite feed stores."""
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
from harvest.fodder_capacity import maximum_monthly_feed
from harvest.food_stocks import periodic_food_year
from harvest.pasture_growth import seasonal_supply, timing_evidence
from local_benchmark_protocol import file_hash, write_json
from rotclimate.river_network import require_harvest_network
from stage_generated_river_governance import background, outline
from stage_generated_river_reach import MODES, input_receipt, load
from stage_seasonal_town_cereal import verified
from stage_town_catchments import REGIONS, north_mask

LAYER = "year_round_fodder"
DIRECTORY = "year_round_fodder"
SCENARIOS = {"fresh": ("Fresh growth only", 0), "store90": ("90-day mean-growth store", 90),
             "store180": ("180-day mean-growth store", 180)}
LOSS = .10
BANDS = (.25, .50, .75)
COLORS = ("#a05556", "#cf8f63", "#bcb579", "#549788", "#236d6b")
LABELS = ("0%", "Above 0 to under 25%", "25–under 50%", "50–under 75%", "75–100%")
NOTE = (
    "Color shows the share of local annual usable forage that can feed the same constant dry-matter intake "
    "in every month of a repeating year. Store size is fixed per cell using days of its mean annual growth, "
    "so a smaller herd can use that store for longer. Stored feed loses 10% of dry matter if held a full year. "
    "Harvested surplus can fill the store. Standing winter forage, crop residues, imports and movement are outside "
    "this scenario. Gray marks cells where the ratio is undefined. These are dry-matter budgets, and usable herd "
    "size also depends on feed quality, water and labor. The former steppe outline is used only for reporting."
)


def validated_stage(stage):
    _, meta, previous = input_receipt(stage)
    coverage = load(stage / "earth_climate_analogue_coverage_receipt.json")
    link_file = stage / "year_round_town_link_time_receipt.json"
    link_time = load(link_file)
    match_file = stage / "matched_town_catchments.json"
    matches = load(match_file)
    if (previous["combined_atlas_sha256"] != coverage["atlas_sha256"]
            or previous["generated_river_network"] != coverage["river_network"]
            or coverage["source_link_time_sha256"] != file_hash(link_file)
            or link_time["sources_sha256"]["matches"] != file_hash(match_file)):
        raise ValueError("Use the paired Earth climate analogue coverage stage")
    return meta, previous, link_time, matches


def source_forage(data, folder, meta, selected, book, mode):
    packet = book["packets"][mode]
    prefix = "" if mode == "raw" else "corrected/"
    for name in ("atlas.bin", "harvest.bin", "harvest.json"):
        verified(folder / name, packet["inputs_sha256"][f"atlases/earth_fit/data/{prefix}{name}"])
    require_harvest_network(folder, meta | selected)
    if selected["harvest"]["fingerprint"] != packet["expected_harvest_fingerprint"]:
        raise ValueError("Pasture and declared Harvest fingerprints differ")
    source = verified(data / packet["grid"], packet["grid_sha256"])
    arrays = climate_arrays(folder, selected)
    temperature, rain, _, _ = surface_months(meta | selected, arrays)
    with np.load(source, allow_pickle=False) as g:
        land = g["land"]
        annual = g["annual_dm"][land].astype(float)
        lean = g["lean_fraction"][land]
    spec = book["specification"]
    supply, resolved = seasonal_supply(temperature[:, land], rain[:, land], annual, spec["phenology"])
    positive = resolved & (annual > 0)
    np.testing.assert_allclose(supply[:, positive].min(0) / (annual[positive] / 12), lean[positive],
                               rtol=2e-6, atol=1e-8)
    return land, annual, resolved, supply, arrays["elev"], source


def compute_scenarios(annual, resolved, supply, year_days):
    use = resolved & (annual > 0)
    upper = supply[:, use] / annual[use]
    result = {}
    sample = np.linspace(0, upper.shape[1] - 1, num=min(113, upper.shape[1]), dtype=int)
    for key, (_, days) in SCENARIOS.items():
        store = days / year_days
        optimum = maximum_monthly_feed(upper, store, annual_loss=LOSS)
        if np.any((optimum < 0.) | (optimum > 1 / 12 + 1e-12)):
            raise ValueError("Year-round feed must remain within the annual resource")
        limit = np.broadcast_to(optimum[sample], (12, len(sample)))
        if len(sample):
            feasible = periodic_food_year(upper[:, sample], limit, store, loss_fraction_year=LOSS, step_days=year_days / 12)
            above = periodic_food_year(upper[:, sample], limit + 1e-5, store,
                                       loss_fraction_year=LOSS, step_days=year_days / 12)
            if np.any(feasible.unmet > 1e-8) or np.any(above.unmet < 1e-7):
                raise ValueError("An independent repeating-stock run disagrees with the intake limit")
        share = np.full(annual.shape, np.nan)
        share[use] = np.minimum(1., optimum * 12)
        result[key] = share
    previous = np.zeros(annual.shape)
    for share in result.values():
        np.testing.assert_array_less(previous[use] - 1e-11, share[use])
        previous = share
    return result, len(sample)


def summaries(share, annual, land, north, nodes, matches, intake):
    positions = np.full(land.size, -1, int)
    positions[np.flatnonzero(land)] = np.arange(land.sum())
    a, b = np.asarray(matches["pairs"], int).reshape(-1, 2).T
    if np.any(positions[nodes] < 0) or not (north.ravel()[nodes[a]].all() and (~north.ravel()[nodes[b]]).all()):
        raise ValueError("Pasture must align with the fixed matched-town inventory")
    groups = {REGIONS[0]: np.flatnonzero(north[land]), REGIONS[1]: np.flatnonzero(~north[land]),
              "Matched north": positions[nodes[a]], "Matched elsewhere": positions[nodes[b]]}
    entries = {}
    for region, indices in groups.items():
        result = dict(entries=len(indices), median_annual_dm_kg_km2=float(np.median(annual[indices])))
        result["scenarios"] = {}
        for case, values in share.items():
            f = values[indices]
            usable = np.isfinite(f)
            result["scenarios"][case] = dict(scored=int(usable.sum()),
                                            median_share=float(np.median(f[usable])) if usable.any() else None,
                                            median_feed_equivalents_km2=float(np.median(f[usable] * annual[indices][usable] / intake))
                                            if usable.any() else None,
                                            entries_without_year_round_feed=int((f == 0).sum()),
                                            entries_at_or_above_half=int((f >= .5).sum()))
        entries[region] = result
    return entries


def render(folder, land, north, elevation, meta, fractions):
    rgb, land_up, size = background(land, elevation, meta)
    edge = ndi.binary_dilation(outline(north, land_up, size)) & land_up
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    shades = np.array([tuple(bytes.fromhex(c[1:])) for c in (*COLORS, "#b9b5b4")]) / 255.
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#b9b5b4", label="Undefined share"),
        dict(color="#534858", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    options = []
    for key, share in fractions.items():
        classes = np.searchsorted(BANDS, share, side="right") + 1
        classes[share == 0] = 0
        classes[~np.isfinite(share)] = len(COLORS)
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
        image.save(folder / f"{key}.webp", lossless=True)
        options.append(dict(value=key, label=SCENARIOS[key][0], file=f"{DIRECTORY}/{key}.webp",
                            items=items, note=NOTE, caption="Share of annual usable dry matter available to a constant intake"))
    default = options[1]
    return dict(id=LAYER, label="Year-round fodder capacity", group="Livelihoods", kind="categories",
                 file=default["file"], items=items, note=NOTE, download=f"{DIRECTORY}/fodder.csv",
                 variants=dict(label="Feed storage", default=default["value"], options=options))


def publish(stage, data, mode, meta, book, link, matches):
    selected = meta if mode == "raw" else meta["corrected_climate"]
    folder = data if mode == "raw" else data / "corrected"
    land, annual, resolved, supply, elevation, source = source_forage(data, folder, meta, selected, book, mode)
    spec = book["specification"]
    fractions, checked = compute_scenarios(annual, resolved, supply, spec["year_days"])
    north = north_mask(land)
    link_path = stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz"
    with np.load(verified(link_path, link["climates"][mode]["fields_sha256"]), allow_pickle=False) as g:
        np.testing.assert_array_equal(north & g["land"], g["north"])
        nodes = g["nodes"]
    intake = spec["reference_intake_kg_dm_day"] * spec["year_days"]
    summary = summaries(fractions, annual, land, north, nodes, matches["climates"][mode]["designs"]["same_roster"], intake)
    target = folder / DIRECTORY
    target.mkdir()
    header = ["row", "column", "former_steppe_target", "annual_usable_dm_kg_km2",
              *(f"{key}_{field}" for key in SCENARIOS for field in ("annual_share", "feed_equivalents_km2"))]
    table = np.column_stack((*np.nonzero(land), north[land], annual,
                             *(v for share in fractions.values() for v in (share, share * annual / intake))))
    np.savetxt(target / "fodder.csv", table, delimiter=",", fmt=("%d", "%d", "%d", "%.5f", *(["%.8f"] * 6)),
               header=",".join(header), comments="")
    layer = render(target, land, north, elevation, meta, fractions)
    return (relocate(layer) if mode == "corrected" else layer), dict(
        pasture_grid_sha256=file_hash(source), sampled_repeating_stock_checks_per_scenario=checked,
        land_cells=int(land.sum()), unresolved_cells=int((~resolved).sum()), summary=summary,
        atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})


def build(stage, output):
    meta, previous, link, matches = validated_stage(stage)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pasture_path = stage / "atlases/earth_fit/data/pasture.json"
    book = load(pasture_path)
    evidence = timing_evidence(book["specification"]["phenology"])
    if book["growth_evidence"] != evidence:
        raise ValueError("The pasture timing evidence must match the calibrated archive")
    receipt = dict(source_atlas_sha256=previous["combined_atlas_sha256"], river_network=previous["generated_river_network"],
                   pasture_sha256=file_hash(pasture_path), producer_sha256=file_hash(Path(__file__)),
                   solver_sha256=file_hash(ROOT / "harvest/fodder_capacity.py"), growth_evidence=evidence,
                   storage_loss_fraction_per_year=LOSS, reference_intake_kg_dm_day=book["specification"]["reference_intake_kg_dm_day"],
                   store_days_of_annual_mean_growth={k: v[1] for k, v in SCENARIOS.items()}, climates={})
    with TemporaryDirectory(prefix="year-round-fodder-", dir=output.parent) as tmp:
        bundle = Path(tmp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        data = atlas / "data"
        for mode in MODES:
            layer, result = publish(stage, data, mode, meta, book, link, matches)
            selected = meta if mode == "raw" else meta["corrected_climate"]
            selected["layers"].append(layer)
            receipt["climates"][mode] = result
        write_json(data / "atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(data / "atlas.json")
        previous["combined_atlas_sha256"] = receipt["atlas_sha256"]
        previous["year_round_fodder"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", previous)
        write_json(bundle / "year_round_fodder_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "year_round_fodder_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve())
