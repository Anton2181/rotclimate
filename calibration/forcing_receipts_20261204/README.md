# Earth forcing receipts and the r71 reference rebuild

Earth local benchmarks now record fingerprints of the prepared atmospheric, ocean and circulation fields. These include the observed vertical velocity, relative humidity, pressure gradients and albedo, as well as the optional fields used in polar and maritime physics. A comparison reports which fields differ. The W45 plan requires receipts from both sides of each pair. A conflicting receipt stops the candidate run without recording a failed physical candidate. Existing archived comparisons can still be read under their original protocol.

The documented recovery control used the r71 parameters, original Iceland and Kolyma definitions, 56 km cells and 1,100 km margin. The warm-cache control reproduced both boxes' archived errors at the printed precision.

| Development box | Archived temperature MAE | Rebuilt temperature MAE | Archived rain loss | Rebuilt rain loss |
| --- | ---: | ---: | ---: | ---: |
| Iceland | 4.95°C | 4.95°C | 1.028 | 1.028 |
| Kolyma coast | 4.62°C | 4.62°C | 0.256 | 0.256 |

The real Iceland probe withheld only the observed 500 hPa vertical velocity. The historical case identity stayed equal across the comparison. The new receipt detected the change and rejected reuse. The initial pilot also exposed a cache precision difference in the frozen-sea fetch. Its first computation returned double precision and the cache read used single precision. The warm-cache repetition reproduced the archived errors and supplied the forcing audit. The rebuild driver now prepares the frozen-sea fetch serially before launching workers.

[Original W44 score excerpt](../ppe_20261123/W44_records/screen_s20.txt) · [Pilot protocol](plan.json) · [Pinned inputs](sources.json)

## Rebuilt reference

All 142 development regions across nine benchmark parts passed numerical and forcing validation. All 12 archived W44 comparisons match at the printed precision for temperature MAE, annual temperature bias and rain loss. The portable reference includes the verified benchmark summaries and their input protocols. The W45 plan for this reference produces the same 41 design points as the original plan.

[Portable reference and rebuild receipt](../../output/forcing_receipts_20261204/ref71_rebuilt/rebuild_receipt.json) · [W45 plan for the rebuilt reference](W45_rebuilt_reference.json)

## Reproduction

Use the repository's existing WorldClim 2.1, WOA18 and NCEP/NCAR R1 download and conversion scripts. Copy or link the WorldClim archives under **data/cache/worldclim**, the WOA18 monthly profiles under **data/cache/woa18**, and the NOAA reanalysis files under **data/cache/earth/ncep**. Prepare the derived fields in the same model checkout as the benchmark.

    python -I scripts/build_woa_sst.py data/cache/woa18 data/cache/earth/woa18_sst_1deg.npz
    python -I scripts/make_frozen_sea.py data/cache/earth/woa18_sst_1deg.npz
    for field in pw slp omega700 rh500 albedo; do python -I scripts/build_ncep_"$field".py; done
    python -I scripts/rebuild_r71_reference.py --source-root /path/to/pinned/raw-sources --out /path/to/ref71-rebuilt --workers 2

The raw source root groups files in **worldclim**, **woa18** and **ncep**. The rebuild verifies their digests, freezes prepared-cache fingerprints and resumes verified work already present in its separate reference directory. The emitted W45 plan uses that rebuilt reference and a separate campaign directory. Each completed part retains its benchmark protocol, numerical certificates and cell checksums. The recovered reference supports a new paired evaluation of the same r71 parameter set. The archived full-precision reference is unavailable for a byte-by-byte comparison.

[WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html) · [NOAA WOA18 temperature profiles](https://www.ncei.noaa.gov/data/oceans/woa/WOA18/DATA/temperature/csv/decav/1.00/) · [NOAA NCEP/NCAR Reanalysis 1](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.derived.html)
