"""Re-evaluate the adopted Binford comparison with distance to ocean only."""
from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from binford_aquatic_inputs import EARTH_KM, unit
from forager_earth_test import FIT_AREAS, ROOT, binford, metrics, miami_npp, run, site_climate, specification
from local_benchmark_protocol import file_hash, write_json
from stage_seasonal_town_cereal import verified
from stage_generated_river_reach import load

BASE = ROOT / "output/forager_binford_20261031"
INPUTS = {
    "binford_0.1.0.tar.gz": "6111ae8aa6e6dc228a32b9ab0db087893d4308980468bf7c6b8f546afd6eb712",
    "ne_10m_ocean.zip": "db626fcd5d50b096b156c78a2cc95011b39f32a61b4e47d147e3f7a77b8b2719",
    "wc2.1_5m_prec.zip": "165da717a77d07e20781da63f9d39670236f0f6804a68527dfaabfb5f11b344e",
    "wc2.1_5m_tavg.zip": "dc963ba01132f42bcb8865c0475f7336b78fd14f65ea1bbfa394619a6770bdad",
}
BASE_HASH = "692571ffa4cae6af6a7c9d0ee8fffde703ea01363fb3ae0033fb2e1adb391e16"
PLAN = ROOT / "calibration/forager_binford_20261031/ocean_shore_sensitivity_20261204.json"
WC_STEP = 1. / 12.


def monthly_climate(archive, variable):
    maps = []
    with ZipFile(archive) as source:
        for month in range(1, 13):
            with Image.open(BytesIO(source.read(f"wc2.1_5m_{variable}_{month:02d}.tif"))) as image:
                raster = np.array(image, dtype=np.float32)
                if (raster.shape != (2160, 4320)
                        or tuple(image.tag_v2[33922]) != (0., 0., 0., -180., 90., 0.)
                        or not np.allclose(image.tag_v2[33550][:2], WC_STEP)):
                    raise ValueError("Expected the declared WorldClim grid")
                raster[raster == np.float32(float(str(image.tag_v2[42113]).strip("\x00 ")))] = np.nan
                maps.append(raster)
    return np.stack(maps)


def ocean_distances(water, path, lat, lon):
    import shapefile
    from shapely import contains_xy, prepare
    from shapely.geometry import shape

    with shapefile.Reader(str(path)) as file:
        ocean = shape(file.shape(0).__geo_interface__)
    prepare(ocean)
    rows, cols = np.nonzero(water)
    ocean_lat = 90. - (rows + .5) * WC_STEP
    ocean_lon = -180. + (cols + .5) * WC_STEP
    ocean_only = contains_xy(ocean, ocean_lon, ocean_lat)
    tree = cKDTree(unit(ocean_lat[ocean_only], ocean_lon[ocean_only]))
    chord, _ = tree.query(unit(lat, lon))
    return np.minimum(600., 2. * EARTH_KM * np.arcsin(np.clip(chord / 2., 0., 1.)))


def earth_sites(files):
    reference = load(verified(BASE / "aquatic_inputs.json", BASE_HASH))["sites"]
    inputs = {(s["name"], round(s["lat"], 4), round(s["lon"], 4)): s for s in reference}
    tavg = monthly_climate(files["wc2.1_5m_tavg.zip"], "tavg")
    precip = monthly_climate(files["wc2.1_5m_prec.zip"], "prec")
    mask = ~np.isfinite(tavg[0])
    cohort = binford(files["binford_0.1.0.tar.gz"])
    cohort = cohort[(cohort["subpop"] == "n") & (cohort["density"].astype(float) > 0)]
    rows, climate = [], []
    for _, row in cohort.iterrows():
        lat, lon = float(row["latitude"]), float(row["longitude"])
        selected = site_climate(tavg, precip, lat, lon)
        if selected is None:
            continue
        entry = inputs[(str(row["name"]), round(lat, 4), round(lon, 4))]
        rows.append(dict(area=str(row["wc.area"]), lat=lat, lon=lon, density_km2=float(row["density"]) / 100,
                         gathering=float(row["gatherin"]), hunting=float(row["hunting"]), fishing=float(row["fishing"]),
                         **{k: float(entry[k]) for k in ("d_coast_km", "sst_annual_c", "w_fresh")}))
        climate.append(selected)
    del tavg, precip
    sites = {key: np.array([row[key] for row in rows]) for key in rows[0]}
    sites["T"], sites["P"] = np.moveaxis(np.asarray(climate), 0, 2)
    sites["npp"] = miami_npp(sites["T"], sites["P"])
    ocean = ocean_distances(mask, files["ne_10m_ocean.zip"], sites["lat"], sites["lon"])
    if np.any(ocean < sites["d_coast_km"] - 1e-6):
        raise ValueError("Ocean-only water must be a subset of the inherited shoreline reference")
    return sites, ocean


def build(source, output):
    files = {name: verified(source / name, digest) for name, digest in INPUTS.items()}
    sites, ocean = earth_sites(files)
    fit = np.isin(sites["area"], list(FIT_AREAS))
    published = load(BASE / "binford_aquatic.json")["configurations"]["D"]
    spec = specification()
    settings = {key: published[key] for key in ("k_terr", "a_marine", "a_fresh")}
    named = {"North American fit": fit, "Other continents": ~fit, "Northern North America": sites["area"] == "NNA"}

    def score(distance):
        trial = run(dict(sites, d_coast_km=distance), "D", spec, **settings)
        diet = {key: trial[key] for key in ("meat_fraction", "mean_fish_share")}
        return {k: metrics(trial["density_people_km2"], sites, mask, diet) for k, mask in named.items()}

    scores = {"nearest_water": score(sites["d_coast_km"])}
    for name, reference in (("North American fit", "fit"), ("Other continents", "test")):
        actual = scores["nearest_water"][name]
        if actual["n"] != published[reference]["n"]:
            raise ValueError("The inherited site cohort did not reproduce")
        for key in ("median_abs_log10_error", "density_spearman", "fish_share_spearman"):
            np.testing.assert_allclose(actual[key], published[reference][key], atol=2e-7, rtol=2e-7)
    scores["ocean_only"] = score(ocean)
    selected_fields = ("n", "median_abs_log10_error", "density_spearman", "fish_share_spearman", "median_fish_share")
    for group_scores in scores.values():
        for group, block in group_scores.items():
            group_scores[group] = {key: block.get(key) for key in selected_fields}
    increase = np.maximum(0., ocean - sites["d_coast_km"])
    changes = {k: dict(sites=int(mask.sum()), ocean_over_one_km_farther=int(np.sum(increase[mask] > 1.)),
                       ocean_over_25_km_farther=int(np.sum(increase[mask] > 25.)),
                       maximum_increase_km=float(increase[mask].max())) for k, mask in named.items()}
    write_json(output, dict(scores=scores, cohort_distance_counts=changes, fitted_configuration=settings,
                            source_sha256={**INPUTS, "aquatic_inputs.json": BASE_HASH,
                                           "binford_aquatic.json": file_hash(BASE / "binford_aquatic.json"),
                                           "protocol": file_hash(PLAN), "runner": file_hash(Path(__file__))}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    build(args.source, args.out)
