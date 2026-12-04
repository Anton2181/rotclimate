"""Map a conserved lake harvest under three observed Earth reference rates."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageColor, ImageDraw
from scipy import ndimage as ndi
from scipy.signal import fftconvolve

from stage_fish_shoreline_sensitivity import (
    GROUPS, MODES, ROOT, file_hash, input_receipt, land_average, load, north_mask, outline,
    relocate, source_layers, verified, write_json,
)
from foraging.export import area_average

LAYER = DIRECTORY = "lake_harvest"
RADIUS_KM = 25.
RATES = {
    "north_america": (2.8, "2.8 kg/ha/year · North American lake mean"),
    "finland": (7.4, "7.4 kg/ha/year · Finland 2024 inland reference"),
    "europe": (13., "13 kg/ha/year · European lake mean"),
}
COLORS = ("#ede1c5", "#c5ce9e", "#8db7a1", "#529399", "#366f88", "#314b73")
BANDS = (1, 25, 100, 250, 500)
LABELS = ("Under 1", "1–under 25", "25–under 100", "100–under 250", "250–under 500", "500 or more")
NOTE = (
    "A reference catch rate sets a fixed wet-weight harvest budget for each mapped lake pixel. "
    "Each allocated kilogram is counted once and shared across land within 25 km of its source. "
    "Lake pixels without nearby land contribute to the unallocated budget. "
    "The rates are measured Earth references applied uniformly as scenarios, in kg of fish per hectare of water per year. "
    "Colors show kg of that catch allocated per square kilometer of land per year. "
    "Boating routes, fishing effort, ice, salinity and catch season are outside this comparison."
)
EVIDENCE = {
    "compiled_lake_rates": "https://repository.library.noaa.gov/view/noaa/36123/noaa_36123_DS1.pdf#page=87",
    "finland_2024_inland_catch": "https://www.luke.fi/en/statistics/fish-catch-and-production-statistics-discontinued/fish-catch-and-production-2024",
    "finland_recreational_catch_table": "https://statdb.luke.fi/PxWeb/pxweb/en/LUKE/LUKE__kal__vapkal/1000_vapkal.px/",
    "finland_2024_water_area": "https://toolbox.finland.fi/wp-content/uploads/sites/2/2024/09/finland-in-figures-2024.pdf#page=39",
}


def lake_footprint(land, lake, cell_km, radius_km=RADIUS_KM, *, source_weight=None):
    """Return each land cell's allocated water-area equivalents and source coverage."""
    if land.shape != lake.shape or np.any(land & lake) or cell_km <= 0 or radius_km < 0:
        raise ValueError("Provide separate land and lake masks and positive cell width")
    weights = np.broadcast_to(np.asarray(1. if source_weight is None else source_weight, float), land.shape)
    if not np.isfinite(weights).all() or np.any(weights < 0):
        raise ValueError("Lake source weights must be finite and nonnegative")
    reach = int(np.ceil(radius_km / cell_km))
    y, x = np.ogrid[-reach:reach + 1, -reach:reach + 1]
    kernel = (np.hypot(y, x) * cell_km <= radius_km).astype(float)
    nearby = np.rint(fftconvolve(land.astype(float), kernel, mode="same")).astype(int)
    assigned = lake & (nearby > 0) & (weights > 0)
    per_recipient = np.divide(weights, nearby, out=np.zeros_like(land, dtype=float), where=assigned)
    direct = fftconvolve(per_recipient, kernel, mode="same")
    on_land = (land & (ndi.distance_transform_edt(~assigned) * cell_km <= radius_km)
               if assigned.any() else np.zeros_like(land))
    result = np.where(on_land, np.maximum(0., direct), 0.)
    np.testing.assert_allclose(result.sum(), weights[assigned].sum(), rtol=1e-12, atol=1e-9)
    return result, assigned


def draw_maps(target, meta, fine_land, north, land, allocated):
    size = meta["width"], meta["height"]
    physical = np.asarray(Image.fromarray(fine_land).resize(size, Image.Resampling.NEAREST))
    edge = ndi.binary_dilation(outline(north, physical, size)) & physical
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    palette = np.array([ImageColor.getrgb(c) for c in COLORS], np.uint8)
    items = [dict(color=c, label=l) for c, l in zip(COLORS, LABELS)] + [
        dict(color="#544753", label="Dashed outline · former steppe target"),
        dict(color="#a3bdcc", label="Generated rivers"),
    ]
    options = []
    for key, (rate, label) in RATES.items():
        codes = np.zeros(land.shape, np.uint8)
        codes[land] = np.searchsorted(BANDS, allocated[land] * 100. * rate, side="right")
        full = np.asarray(Image.fromarray(codes).resize(size, Image.Resampling.NEAREST))
        rgb = palette[full]
        rgb[~physical] = [207, 225, 238]
        image = Image.fromarray(rgb)
        draw = ImageDraw.Draw(image)
        for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
            draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
        draw.point(list(zip(x[dash], y[dash])), fill="#544753")
        image.save(target / f"{key}.webp", lossless=True)
        options.append(dict(value=key, label=label, file=f"{DIRECTORY}/{key}.webp", items=items, note=NOTE,
                            caption="Allocated annual catch · kg wet weight/km² of land"))
    default = options[1]
    return dict(id=LAYER, label="Lake harvest near shores", group="Foraging", kind="categories",
                file=default["file"], items=items, note=NOTE, download=f"{DIRECTORY}/lake_harvest.csv",
                variants=dict(label="Harvest reference", default=default["value"], options=options))


def matched_summary(stage, link, matches, mode, land, allocated):
    path = stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz"
    with np.load(verified(path, link["climates"][mode]["fields_sha256"]), allow_pickle=False) as g:
        hi, wi = g["land"].shape
        y, x = np.unravel_index(g["nodes"], (hi, wi))
        native_north = g["north"].ravel()[g["nodes"]]
    row, col = ((y + .5) * land.shape[0] / hi).astype(int), ((x + .5) * land.shape[1] / wi).astype(int)
    a, b = np.asarray(matches["climates"][mode]["designs"]["same_roster"]["pairs"], int).T
    if not land[row, col].all() or not native_north[a].all() or native_north[b].any():
        raise ValueError("The matched roster does not agree with the reporting geometry")
    lookup = allocated[row, col]
    central = 100. * RATES["finland"][0]
    return {group: dict(towns=len(ix), towns_with_lake_allocation=int(np.sum(lookup[ix] > 0)),
                        towns_at_or_above_100_kg_km2_year=int(np.sum(lookup[ix] * central >= 100.)),
                        median_kg_km2_year=float(np.median(lookup[ix]) * central))
            for group, ix in zip(GROUPS, (a, b))}


def build(stage, output):
    data, meta, prior = input_receipt(stage)
    path = stage / "fish_shoreline_sensitivity_receipt.json"
    shoreline = load(path)
    contact = load(verified(stage / "seasonal_town_contact_receipt.json", shoreline["seasonal_contact_sha256"]))
    link = load(verified(stage / "year_round_town_link_time_receipt.json", contact["year_round_links_sha256"]))
    matches = load(verified(stage / "matched_town_catchments.json", link["sources_sha256"]["matches"]))
    if (shoreline["atlas_sha256"] != prior["combined_atlas_sha256"]
            or shoreline["river_network"] != prior["generated_river_network"]):
        raise ValueError("Use the paired fish shoreline sensitivity stage")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    layer_source = source_layers()
    fine, lakes = layer_source["land"], layer_source["lake"]
    cell_km = meta["mi_per_px"] * 1.609344 * meta["width"] / fine.shape[1]
    fine_allocated, assigned = lake_footprint(fine, lakes, cell_km)
    shape = tuple(load(data / meta["foraging"]["metadata"])["shape"])
    fine_area = cell_km ** 2
    land_area = area_average(fine, shape) * fine.size / np.prod(shape) * fine_area
    land = land_area > 0
    allocated = land_average(fine_allocated, fine, shape)
    np.testing.assert_allclose(np.sum(allocated * land_area), fine_area * assigned.sum(), rtol=2e-12)
    north = north_mask(land)
    north_area = float(np.sum(allocated[north] * land_area[north]))
    lake_area, allocated_area = float(lakes.sum() * fine_area), float(assigned.sum() * fine_area)
    receipt = dict(
        source_atlas_sha256=prior["combined_atlas_sha256"], river_network=prior["generated_river_network"],
        sources=EVIDENCE, fish_shoreline_sha256=file_hash(path), producer_sha256=file_hash(Path(__file__)),
        radius_km=RADIUS_KM, lake_area_km2=lake_area, allocated_lake_area_km2=allocated_area,
        land_area_km2=float(land_area.sum()), former_steppe_lake_area_equivalent_km2=north_area,
        scenarios={key: dict(rate_kg_water_ha_year=rate, total_kg_year=lake_area * rate * 100.,
                             allocated_kg_year=allocated_area * rate * 100.,
                             unallocated_kg_year=(lake_area - allocated_area) * rate * 100.,
                             allocated_to_former_steppe_target_kg_year=north_area * 100. * rate)
                   for key, (rate, _) in RATES.items()}, climates={})
    with TemporaryDirectory(prefix="lake-harvest-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        target = atlas / "data" / DIRECTORY
        target.mkdir()
        layer = draw_maps(target, meta, fine, north, land, allocated)
        columns = (*np.nonzero(land), north[land], land_area[land], allocated[land],
                   *(allocated[land] * rate * 100. for rate, _ in RATES.values()))
        np.savetxt(target / "lake_harvest.csv", np.column_stack(columns), delimiter=",", comments="",
                   header=",".join(("row", "column", "former_steppe_target", "land_area_km2",
                                    "allocated_lake_area_km2_per_land_km2",
                                    *(f"{key}_kg_wet_per_land_km2_year" for key in RATES))),
                   fmt=("%d", "%d", "%d", *(["%.10g"] * (2 + len(RATES)))))
        shutil.copytree(target, atlas / "data" / "corrected" / DIRECTORY)
        files = {p.name: file_hash(p) for p in sorted(target.iterdir())}
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            receipt["climates"][mode] = dict(land_cells=int(land.sum()), atlas_artifacts=files,
                                            summary=matched_summary(stage, link, matches, mode, land, allocated))
        write_json(atlas / "data/atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        prior["combined_atlas_sha256"] = receipt["atlas_sha256"]
        prior["lake_harvest"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", prior)
        write_json(bundle / "lake_harvest_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "lake_harvest_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve())
