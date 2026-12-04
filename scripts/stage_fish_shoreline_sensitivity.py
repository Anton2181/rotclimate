"""Map how distance to inland shores contributes to the adopted fish input."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageColor
from scipy import ndimage as ndi

from stage_seasonal_town_contact import (
    GROUPS, MODES, ROOT, file_hash, input_receipt, load, relocate, verified, write_json,
)
from foraging.export import land_average
from foraging.forcing import aquatic_annual
from foraging.validation import read_packet
from rotclimate.geography import source_layers
from stage_generated_river_governance import outline
from stage_town_catchments import north_mask

LAYER = DIRECTORY = "fish_shoreline_sensitivity"
COLORS = ("#ede1c5", "#c5ce9e", "#8db7a1", "#529399", "#366f88", "#314b73")
VARIANTS = {
    "water": "Nearest water · inherited supply",
    "ocean": "Ocean-only distance · sensitivity",
    "inland_effect": "Share from the inland shore effect",
}
SUPPLY_LABELS = ("Under 10", "10–under 50", "50–under 150", "150–under 400", "400–under 1,000", "1,000 or more")
SHARE_LABELS = ("Under 1%", "1–under 10%", "10–under 25%", "25–under 50%", "50–under 75%", "75% or more")
NOTE = (
    "The inherited fish input uses distance to the nearest water for its coastal term, including large lakes. "
    "The sensitivity case measures that distance to the ocean and keeps river and lake supply terms the same. "
    "The share view gives the fraction of inherited fish input lost under this substitution. "
    "These are model food inputs before catch, in kg dry matter per square kilometer of land per year. "
    "The comparison does not estimate local fishing yields or settlement population."
)


def audit_fields(folder, selected, book, fine, meta, mode):
    packet, fields = read_packet(folder)
    declared = book["climate_inputs"][mode]["climate_sha256"]
    if (packet["fingerprint"] != selected["foraging"]["fingerprint"]
            or packet["inputs"]["physical_metadata"]["river_network"] != book["generated_river_network"]
            or packet["inputs"]["climate_sha256"] != declared
            or file_hash(folder / "atlas.bin") != declared):
        raise ValueError(f"{mode} has a different staged foraging packet or generated river network")
    fine_land, lake = fine["land"], fine["lake"]
    sea = ~fine_land & ~lake
    scale = meta["mi_per_px"] * 1.609344 * meta["width"] / fine_land.shape[1]
    cfg = packet["parameters"]["aquatic"]
    shape = tuple(packet["shape"])

    def weight(water):
        coast = np.exp(-ndi.distance_transform_edt(~water) * scale / cfg["coast_scale_km"])
        return land_average(coast, fine_land, shape)

    land = fields["land_fraction"] > 0
    old, new = weight(~fine_land)[land], weight(sea)[land]
    np.testing.assert_allclose(old, fields["aquatic_coast_weight"][land], rtol=2e-6, atol=1e-10)
    if np.any(new > old + 1e-14):
        raise ValueError("Dropping inland water cannot increase the coastal term")
    sst = fields["aquatic_sst_c"][land].astype(float)
    fresh = fields["aquatic_w_fresh"][land].astype(float)
    river = fields["aquatic_river_index"][land].astype(float)
    lake_share = fields["aquatic_lake_share"][land].astype(float)
    np.testing.assert_allclose(river + cfg["lake_weight"] * lake_share, fresh, rtol=2e-7, atol=5e-7)
    baseline = aquatic_annual(old, sst, fresh, cfg)
    ocean = aquatic_annual(new, sst, fresh, cfg)
    np.testing.assert_allclose(baseline, fields["aquatic_annual_aquatic_kgdm_km2"][land], rtol=2e-6, atol=5e-6)
    share = np.divide(baseline - ocean, baseline, out=np.full_like(baseline, np.nan), where=baseline > 0)
    if np.any(share < -1e-12) or np.any(share > 1):
        raise ValueError("Shoreline dependence must be a share of the inherited input")
    fields_out = dict(water=baseline, ocean=ocean, inland_effect=np.maximum(share, 0), river_index=river,
                      lake_share=lake_share, cell_area_km2=fields["cell_area_km2"][land])
    return packet, land, fields_out


def summarize(values, groups):
    out = {}
    for label, cells in groups.items():
        water, ocean, effect, area = (values[key][cells] for key in ("water", "ocean", "inland_effect", "cell_area_km2"))
        out[label] = dict(entries=len(cells), median_inherited=float(np.median(water)), median_ocean=float(np.median(ocean)),
                          median_inland_effect=float(np.nanmedian(effect)), entries_above_one_percent=int(np.sum(effect >= .01)),
                          entries_above_half=int(np.sum(effect >= .5)),
                          inherited_input_weighted_inland_effect=float(np.sum((water - ocean) * area) / np.sum(water * area)))
    return out


def render(target, land, north, fine_land, values, meta):
    size = meta["width"], meta["height"]
    physical = np.asarray(Image.fromarray(fine_land).resize(size, Image.Resampling.NEAREST))
    edge = ndi.binary_dilation(outline(north, physical, size)) & physical
    y, x = np.nonzero(edge)
    dash = (x + y) % 12 < 7
    palette = np.array([ImageColor.getrgb(c) for c in (*COLORS, "#e1dacd")], np.uint8)
    options = []
    for key, name in VARIANTS.items():
        effect = key == "inland_effect"
        bands, labels = ((.01, .10, .25, .50, .75), SHARE_LABELS) if effect else ((10, 50, 150, 400, 1000), SUPPLY_LABELS)
        codes = np.full(land.shape, len(COLORS), np.uint8)
        observed = values[key]
        codes[land] = np.where(np.isfinite(observed), np.searchsorted(bands, observed, side="right"), len(COLORS))
        full = np.asarray(Image.fromarray(codes).resize(size, Image.Resampling.NEAREST))
        rgb = palette[full]
        rgb[~physical] = [207, 225, 238]
        image = Image.fromarray(rgb)
        draw = ImageDraw.Draw(image)
        for x0, y0, x1, y1, *_ in meta["rivers_sim"]:
            draw.line((x0, y0, x1, y1), fill="#a3bdcc", width=1)
        draw.point(list(zip(x[dash], y[dash])), fill="#544753")
        image.save(target / f"{key}.webp", lossless=True)
        items = [dict(color=c, label=l) for c, l in zip(COLORS, labels)] + [
            dict(color="#e1dacd", label="No inherited input or outside grid" if effect else "Land outside the foraging grid"),
            dict(color="#544753", label="Dashed outline · former steppe target"),
            dict(color="#a3bdcc", label="Generated rivers"),
        ]
        caption = "Share of inherited fish input" if effect else "Input · kg dry matter/km² of land/year"
        options.append(dict(value=key, label=name, file=f"{DIRECTORY}/{key}.webp", items=items, note=NOTE, caption=caption))
    default = options[-1]
    return dict(id=LAYER, label="Fish input and inland shores", group="Foraging", kind="categories",
                file=default["file"], items=default["items"], note=NOTE,
                download=f"{DIRECTORY}/fish_shoreline.csv",
                variants=dict(label="Shoreline input", default=default["value"], options=options))


def build(stage, output):
    data, meta, prior = input_receipt(stage)
    contact_path = stage / "seasonal_town_contact_receipt.json"
    contact = load(contact_path)
    link = load(verified(stage / "year_round_town_link_time_receipt.json", contact["year_round_links_sha256"]))
    match_path = verified(stage / "matched_town_catchments.json", link["sources_sha256"]["matches"])
    matched = load(match_path)
    if (contact["atlas_sha256"] != prior["combined_atlas_sha256"]
            or contact["river_network"] != prior["generated_river_network"]):
        raise ValueError("Use the paired seasonal-contact stage")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fine = source_layers()
    receipt = dict(source_atlas_sha256=prior["combined_atlas_sha256"], river_network=prior["generated_river_network"],
                   producer_sha256=file_hash(Path(__file__)), seasonal_contact_sha256=file_hash(contact_path),
                   matched_sites_sha256=file_hash(match_path), climates={})
    with TemporaryDirectory(prefix="fish-shoreline-", dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        shutil.copytree(stage, bundle)
        atlas = bundle / "atlases/earth_fit"
        for mode in MODES:
            selected = meta if mode == "raw" else meta["corrected_climate"]
            source = data if mode == "raw" else data / "corrected"
            target = atlas / "data" / source.relative_to(data) / DIRECTORY
            target.mkdir()
            packet, land, values = audit_fields(source, selected, prior, fine, meta, mode)
            north = north_mask(land)
            link_path = stage / f"output/year_round_town_link_time/town_link_time_{mode}.npz"
            with np.load(verified(link_path, link["climates"][mode]["fields_sha256"]), allow_pickle=False) as g:
                hi, wi = g["land"].shape
                y, x = np.unravel_index(g["nodes"], (hi, wi))
                native_north = g["north"].ravel()[g["nodes"]]
            row, col = ((y + .5) * land.shape[0] / hi).astype(int), ((x + .5) * land.shape[1] / wi).astype(int)
            positions = np.full(land.shape, -1, int)
            positions[land] = np.arange(land.sum())
            a, b = np.asarray(matched["climates"][mode]["designs"]["same_roster"]["pairs"], int).T
            view = positions[row, col]
            if (np.any(view < 0) or not native_north[a].all() or native_north[b].any()):
                raise ValueError(f"{mode} matched towns lost their coarse-cell geometry")
            groups = {"Former steppe target": np.flatnonzero(north[land]), "Other land": np.flatnonzero(~north[land]),
                      GROUPS[0]: view[a], GROUPS[1]: view[b]}
            layer = render(target, land, north, fine["land"], values, meta)
            selected["layers"].append(relocate(layer) if mode == "corrected" else layer)
            table = np.column_stack((*np.nonzero(land), north[land], *values.values()))
            np.savetxt(target / "fish_shoreline.csv", table, delimiter=",", comments="",
                       header=",".join(("row", "column", "former_steppe_target", *values.keys())),
                       fmt=("%d", "%d", "%d", *(["%.9g"] * len(values))))
            receipt["climates"][mode] = dict(land_cells=int(land.sum()), foraging_sha256=packet["binary_sha256"],
                                            summary=summarize(values, groups),
                                            atlas_artifacts={p.name: file_hash(p) for p in sorted(target.iterdir())})
        receipt["identical_climate_artifacts"] = (receipt["climates"]["raw"]["atlas_artifacts"]
                                                   == receipt["climates"]["corrected"]["atlas_artifacts"])
        write_json(atlas / "data/atlas.json", meta)
        receipt["atlas_sha256"] = file_hash(atlas / "data/atlas.json")
        prior["combined_atlas_sha256"] = receipt["atlas_sha256"]
        prior["fish_shoreline_sensitivity"] = {m: r["atlas_artifacts"] for m, r in receipt["climates"].items()}
        write_json(bundle / "stage_receipt.json", prior)
        write_json(bundle / "fish_shoreline_sensitivity_receipt.json", receipt)
        shutil.copyfile(ROOT / "atlas/evidence.js", atlas / "evidence.js")
        bundle.rename(output)
    print(output / "fish_shoreline_sensitivity_receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage.resolve(), args.out.resolve())
