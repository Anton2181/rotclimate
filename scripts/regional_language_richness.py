"""Transfer the Earth-tested language richness fit to complete atlas regions."""
from __future__ import annotations

import csv
import json

import numpy as np
from PIL import Image, ImageColor

from harvest.export import climate_arrays, digest, surface_months
from language_map_preview import BLOCK_KM, CROP_KEYS, SUMMARY_2C, packet

MODE = "language_regional_richness"
STEP_DEG = 2
LIMITS = np.array([1, 2, 4, 8, 16])
RICHNESS_COLORS = ("#f1e9d8", "#e7c89b", "#d79973", "#a95c62", "#6b3962", "#342650")
UNSUPPORTED = "#c8cac6"
OCEAN = "#d6e3f0"
MILES_TO_KM = 1.609344


def region_indices(meta, shape):
    """IDs in a local east/north grid with two-degree bands."""
    h, w = shape
    scale = meta["mi_per_px"] * MILES_TO_KM
    width_km, height_km = meta["width"] * scale, meta["height"] * scale
    row, col = np.ogrid[:h, :w]
    x = ((col + .5) / w - .5) * width_km
    y = (.5 - (row + .5) / h) * height_km
    bearing = np.radians(meta.get("north_bearing", 0))
    sine, cosine = np.sin(bearing), np.cos(bearing)
    north = x * sine + y * cosine
    east = x * cosine - y * sine
    centre_lat = meta["lat_center"]
    earth_degree_km = BLOCK_KM / STEP_DEG
    latitude = centre_lat + north / earth_degree_km
    band = np.floor(latitude / STEP_DEG).astype(int)
    band_width = BLOCK_KM * np.cos(np.radians((band + .5) * STEP_DEG))
    if np.any(band_width <= 0):
        raise ValueError("Regional richness grid requires latitudes away from the poles")
    column = np.floor(east / band_width).astype(int)
    keys, index = np.unique(np.column_stack((band.ravel(), column.ravel())), axis=0, return_inverse=True)
    lat_south = keys[:, 0] * STEP_DEG
    lon_west = keys[:, 1] * STEP_DEG
    block_width = BLOCK_KM * np.cos(np.radians(lat_south + STEP_DEG / 2))
    complete = np.ones(len(keys), bool)
    for north_corner in (0, 1):
        n = (lat_south + north_corner * STEP_DEG - centre_lat) * earth_degree_km
        for east_corner in (0, 1):
            e = (keys[:, 1] + east_corner) * block_width
            px, py = n * sine + e * cosine, n * cosine - e * sine
            complete &= (np.abs(px) <= width_km / 2) & (np.abs(py) <= height_km / 2)
    return index.reshape(shape), lat_south, lon_west, complete, block_width


def summarize_regions(meta, land, fields, coefficients):
    index, south, west, complete, widths = region_indices(meta, land.shape)
    ids = index[land]
    n = len(south)
    if not ids.size:
        raise ValueError("Regional richness requires an atlas with land")
    total = np.bincount(index.ravel(), minlength=n)
    land_count = np.bincount(ids, minlength=n)
    land_fraction = land_count / total

    def average(values):
        if values.shape != land.shape or not np.isfinite(values[land]).all():
            raise ValueError("Regional richness requires complete land inputs")
        sums = np.bincount(ids, weights=values[land], minlength=n)
        return np.divide(sums, land_count, out=np.zeros(n), where=land_count > 0)

    def spread(values, mean):
        deviations = (values[land] - mean[ids]) ** 2
        sums = np.bincount(ids, weights=deviations, minlength=n)
        return np.sqrt(np.divide(sums, land_count, out=np.zeros(n), where=land_count > 0))

    crop_mean = average(fields["crop_suitability"])
    elevation_mean = average(fields["elevation_m"])
    features = {
        "T": average(fields["temperature_c"]),
        "logP": np.log10(np.maximum(average(fields["precipitation_mm"]), 1)),
        "logNPP": np.log10(np.maximum(average(fields["npp"]), 1)),
        "rug": np.log10(1 + spread(fields["elevation_m"], elevation_mean)),
        "s_std": spread(fields["crop_suitability"], crop_mean),
        "s_mean": crop_mean,
    }
    supported = complete & (land_fraction >= .5) & (crop_mean >= .05)
    fitted = np.full(n, coefficients["coef_all"]["intercept"])
    for key, values in features.items():
        fitted += coefficients["coef_all"][key] * (values - coefficients["mu"][key]) / coefficients["sd"][key]
    richness = np.maximum(0, np.expm1(fitted))
    rows = []
    for i in np.flatnonzero(land_count):
        if not complete[i]:
            status = "partial_region"
        elif land_fraction[i] < .5:
            status = "insufficient_land"
        elif crop_mean[i] < .05:
            status = "insufficient_crop_suitability"
        else:
            status = "modeled"
        rows.append(dict(region=int(i), south_latitude=int(south[i]), west_relative_longitude=int(west[i]),
                         north_south_km=BLOCK_KM, east_west_km=float(widths[i]), land_fraction=float(land_fraction[i]),
                         status=status, modeled_languages=float(richness[i]) if supported[i] else None,
                         **{key: float(values[i]) for key, values in features.items()}))
    return index, supported, richness, rows


def add_regional_richness(atlas, meta):
    data = atlas / "data"
    corrected = meta.get("corrected_climate")
    if corrected:
        folder = (data / corrected["binary"]).parent
        selected = {**meta, **{key: corrected[key] for key in ("arrays", "lapse12", "cell_px")}}
        source = "Earth-corrected climate"
    else:
        folder = data
        selected = meta
        source = "raw climate"
    arrays = climate_arrays(folder, selected)
    land = arrays["cls"] != 255
    temperature, precipitation, _, _ = surface_months(selected, arrays)
    harvest, _ = packet(folder, "harvest", sub="")
    benchmark = json.loads(SUMMARY_2C.read_text())
    if benchmark["verdict"] != "C1":
        raise ValueError("Regional language view expects the adopted C1 model")
    crop = np.maximum.reduce([np.nan_to_num(harvest[key]) for key in CROP_KEYS]) * harvest["arable"]
    fields = dict(temperature_c=temperature.mean(0), precipitation_mm=precipitation.sum(0),
                  crop_suitability=np.clip(crop / benchmark["s_ref_kcal"], 0, 1),
                  npp=harvest["npp"], elevation_m=arrays["elev"])
    index, supported, richness, rows = summarize_regions(meta, land, fields, benchmark["models"]["C1"])
    colors = np.array([ImageColor.getrgb(color) for color in RICHNESS_COLORS], np.uint8)
    rgb = colors[np.searchsorted(LIMITS, richness, side="right")[index]]
    rgb[~supported[index]] = ImageColor.getrgb(UNSUPPORTED)
    # A thin grid keeps adjacent regions with the same color distinguishable.
    border = np.zeros(land.shape, bool)
    border[1:] |= index[1:] != index[:-1]
    border[:, 1:] |= index[:, 1:] != index[:, :-1]
    rgb[border & land] = (.72 * rgb[border & land]).astype(np.uint8)
    rgb[~land] = ImageColor.getrgb(OCEAN)
    image = Image.fromarray(rgb).resize((meta["width"], meta["height"]), Image.Resampling.NEAREST)
    image.save(data / f"{MODE}.webp", "WEBP", lossless=True)
    with (data / f"{MODE}.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    c1 = benchmark["models"]["C1"]["heldout_r2"]
    c0 = benchmark["models"]["C0"]["heldout_r2"]
    labels = ("Under 1", "1 to under 2", "2 to under 4", "4 to under 8", "8 to under 16", "16 or more")
    layer = dict(
        id=MODE, label="Regional language richness", group="Languages", kind="categories",
        items=[dict(color=color, label=label) for color, label in zip(RICHNESS_COLORS, labels)]
              + [dict(color=UNSUPPORTED, label="Outside model coverage")],
        file=f"{MODE}.webp", download=f"{MODE}.csv", controls=[],
        note=(f"Modeled languages per region from {source}. Regions have the scale of the 2° Earth study. "
              f"The model used {benchmark['blocks']:,} Glottolog regions, with test regions held out by macroarea "
              f"(R² {c1:.2f} on log counts, {c0:.2f} for climate alone). Gray covers map-edge regions or regions "
              "below the study’s land or crop suitability thresholds. Counts are fitted on a log scale "
              "and converted back to languages."),
    )
    layers = meta["layers"]
    layers[:] = [row for row in layers if row["id"] != MODE]
    density_index = next((i for i, row in enumerate(layers) if row["id"] == "language_density"), len(layers) - 1)
    layers.insert(density_index + 1, layer)
    hashes = dict(fit_summary=digest(SUMMARY_2C), climate=digest(folder / "atlas.bin"),
                  harvest=digest(folder / "harvest.bin"), harvest_metadata=digest(folder / "harvest.json"))
    meta.setdefault("languages", {})["regional_richness"] = dict(
        climate=source, modeled_regions=int(supported.sum()), land_regions=len(rows),
        region_degrees=STEP_DEG, heldout_r2_log_counts=c1, inputs_sha256=hashes,
    )
