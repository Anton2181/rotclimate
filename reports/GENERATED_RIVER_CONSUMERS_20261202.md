# Generated rivers in settlement and resource maps — 2 December 2026

The r71 atlas displays a generated drainage network, but the previous farming,
freshwater, foraging and boat-network builders read the drawn raster. This
change makes the published `rivers_sim` geometry their common input. It fixes a
source inconsistency; it does not establish a new Earth accuracy gain.

## Shared geometry and consumers

`rotclimate/river_network.py` reconstructs source-pixel D8 channels, discharge
classes and physical edge lengths. It rejects missing or malformed geometry,
out-of-map endpoints and conflicting receivers. Explicitly empty networks are
valid. Duplicate segments and shared endpoints do not add length. Coarsening
conserves total length; it does not turn a fine tributary into extra water.

| Consumer | Generated-network input |
| --- | --- |
| Harvest and allocated population | River/lake distance, small/large-channel irrigation and HAND |
| Delta fans | Generated channels for mouth eligibility and height above channels |
| Foraging | Generated edge length in the freshwater index |
| Settlement placement | Generated freshwater distance through shared Harvest geometry |
| Transport, trade and administrative access | Generated large-channel mask; all call sites supply the selected atlas metadata |
| Pasture, presence and collection work | Shared water geometry and generated river crossings |
| Static, atlas, political and satellite maps | Generated river overlays, including standalone land-page outputs |

Geography caches and physical metadata include a generated-network identity.
Exports also hash the shared implementation. Dependent map builders reject a
Harvest packet lacking matching generated-river provenance, preventing a new
river graph being combined with old drawn-river food/population inputs.
Satellite climate caches now carry their generated geometry; old caches fail
with an instruction to regenerate instead of silently falling back to drawings.

The corrected climate rebuild uses the atlas's published network in its
renderers and exporters. It carries the corrected Harvest provenance into
the atlas so downstream builders can check the same network identity. The
interactive overlay includes all 16,160 published segments, including the
10,262 below 15 m³/s, in both climate views.

The drawn raster remains a **reference** for terrain conditioning, source-data
inspection and independent river-fit scores. Replacing a validation target with
the generated prediction would make that comparison circular. These uses are
separate from feeding the economic model or painting its output maps.

## r71 geometry audit

On the maintained source commit `a268de533abbad8bf57775a0f61cca4305a26335`:

| Quantity | Value |
| --- | ---: |
| Source raster | 926 × 2,000 pixels |
| Drawn reference river land pixels | 27,646 |
| Generated river land pixels | 38,619 |
| Generated pixels absent from the drawing | 11,084 |
| Generated edge length over land | 90,236.62 km |
| Median land distance to mapped freshwater, drawn → generated | 35.73 → 17.46 km |
| Land with shorter freshwater distance | 49.73% |

The production-sized 463 × 1,000 Harvest geometry was derived using r71
metadata and the existing v22 terrain. Water distances and irrigation are finite
on land, and irrigation stays in [0,1]. Harvest and population both rebuilt on
the published raw and corrected climate packets in staging. The corrected
scenario's food capacity rose 2.0% and its central endemic population budget
rose 7.7% relative to the published files. Those are changes in model outputs
under the river-source migration. They need validation before interpretation
as changes in irrigated area or population.

The same staged river identity passed the raw and corrected foraging exports
and trade and administrative routing preparation. Both routing grids contain
1,494 large-channel cells. Foraging passed the packet checks in both views.
The share of land reaching the model's strict repeatable annual state fell
from 19.7% to 16.4% in raw climate and from 21.0% to 17.3% in corrected climate.
The published foraging maps use averages over the model's evaluation window.
The lower convergence share warrants review alongside the change in fish supply.

The follow-up passed 86 focused tests across generated-source consumers,
foraging, transport, pasture, population, settlement primitives and atlas
rendering. These cover generated-only tributaries with an empty drawn raster,
length conservation, HAND, invalid drainage, missing-cache rejection and
stale-Harvest rejection. Chromium verified all published segments in both
climate views.

Reproduce without modifying atlas assets:

```sh
.venv/bin/python -I scripts/audit_generated_rivers.py --atlas atlases/earth_fit
```

The audit writes `output/generated_rivers_20261202/audit.json` and a diagnostic
map with source/implementation identities. Full cascade rebuilding is separate.

## Earth calibration and release boundary

The existing small/large-channel distance responses, HAND scales, fish resource
parameters and boat speeds are retained. The 200 m³/s class comes from the
existing generated-river display breakpoint. It is an explicit **large-channel
scenario**, not a new empirical navigability threshold: depth, slope, obstructions,
seasonal discharge, boats and landing access still matter. The inherited
map/reference river-density adjustments likewise need re-evaluation with the
generated network; they are not newly calibrated by this migration.

No live atlas, population budget, empirical fit, Earth holdout or historical
receipt is changed. The new water geometry can materially change downstream
results, so rebuilding and checking Harvest → population → settlements/supply →
transport/administration → foraging/pasture/presence must be one coherent release.
Historical exact-byte replays require their original code and input snapshots.

Next development: qualify generated-network water access and navigability on
Earth with matched spatial resolution before claiming improved food or control
skill. In parallel, settlement-size dispersion remains the next numerical
settlement study: freeze its protocol before fitting, preserve the buffered
geographic holdouts, compare both baseline and population-feature models, and
retain the northeastern failure and area-total biases. The original 664-area
target array is available in the parent measurement-pilot design packet: its
SHA-256 matches the Roman benchmark's frozen preparation receipt. Use that
verified original, with the archived eligibility and buffered geometry, rather
than recovering observations from rounded display values. No dispersion fit was
run during this source-consistency change.
