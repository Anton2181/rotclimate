# Roads and administrative depth in the Earth reference data

In the Seshat sample, a polity's road code adds information about its recorded administrative depth. It modestly improves geographic transfer beyond the size of the largest settlement and the number of settlement tiers. For four or more administrative levels, average held-out log loss across six broad regions falls from **0.476 to 0.410** using the lower reported bounds for the settlement predictors and direct present or absent road codes. It falls from **0.388 to 0.355** using the upper bounds. The date audit finds **no clean road adoption window**, leaving the sequence from roads to administration unresolved.

Seshat's road field concerns deliberately built links between places which the polity built or maintained. It excludes paths worn by use and streets inside towns. Its administrative field counts levels of people in the longest governing chain, including central bureaucracies and territorial hierarchies. These definitions describe infrastructure and administration in the polities already being observed. They do not measure how many other towns a place could reach or whether the roads predated a regional institution. [Seshat data and codebook](https://seshatdatabank.info/data) · [Pinned Polaris workbook](https://github.com/Seshat-Global-History-Databank/build_polaris_dataset/blob/55ca5fbc2b563ddbbc1a3413071d4bd243d0a5fa/Polaris2026.xlsx)

## What can be dated

Across 626 polities, 465 road records include 12 with both dates, and 570 administrative-level records include 44 with both dates. Three polities have both variables with explicit dates. Two have usable dated records for both after excluding flags, unknown road codes, malformed values and out-of-scope dates. One clean mention of a road dates its documented presence. Establishing an adoption window requires a dated absence followed by a dated presence, with nonoverlapping compatible observations.

For a separate administrative rise, valid earlier and later intervals must put the hierarchy wholly below and wholly at or above the threshold, respectively. Three polities have such a window for four levels, and two have one for three levels. None of the 626 polities has a clean road adoption window, so there is no within-polity ordering to compare. Parent polity dates are used only in the same-period comparison. Even the much more detailed Itiner-e Roman road inventory says it lacks comparable road construction and change dates across the empire. [Itiner-e publication](https://doi.org/10.1038/s41597-025-06140-z)

## Same-period geographic transfer

The base model uses two predictors, the logarithm of the largest settlement's population and the number of settlement tiers. The second model adds the road code. Both use the same records, a fixed ridge penalty, and standardization from the training regions alone. Primary scores weight the six broad regions equally. The lower and upper columns below independently use the published predictor bounds. They are sensitivity runs, not confidence intervals. Lower log loss is better.

| Administrative outcome and road codes | Polities | Lower bounds, base → plus roads | Upper bounds, base → plus roads |
| --- | ---: | ---: | ---: |
| At least four levels, direct | 117 | 0.476 → 0.410 | 0.388 → 0.355 |
| At least four levels, direct and inferred | 158 | 0.408 → 0.349 | 0.328 → 0.296 |
| At least three levels, direct | 121 | 0.463 → 0.386 | 0.408 → 0.377 |
| At least three levels, direct and inferred | 159 | 0.414 → 0.349 | 0.359 → 0.333 |

Each fit uses a single clean coding per variable per polity with a common overlapping scope. The previously documented Seshat convention lets an undated singleton inherit its parent polity interval. In the 117-polity direct comparison at four levels, 95 polities have all four variables undated and 22 have one explicitly dated variable. Coding one observation over an interval does not establish that the coded feature existed through every year in that interval. Numeric outcomes that straddle the threshold are excluded. Road codes with unknown status remain outside both comparisons.

The direct four-level result is uneven across regions. Adding the road code helps five of six regions at both predictor bounds and worsens the East Asia and Pacific holdout at both bounds. Its largest gain in that comparison is in the Americas, where just one of 15 included cases has four or more levels. Europe and Africa each have only one direct case below four levels. The small and uneven complete-case sample can favor polities with better numerical records.

## Implication for the northern atlas

Retain the distinction between terrain-and-waterway access and the access that appears once the atlas's existing roads and tracks are included. The Earth result qualifies the political interpretation of that comparison. Roads can describe an already organized landscape. A predictor of emergence would measure connectivity independently of prior jurisdiction, or use dated networks that predate a documented shift in governing tiers. The Seshat road effect cannot be used as a coefficient for that purpose. This review adds an Earth benchmark, with no change to the simulated settlements or political affiliations.

## Run

```sh
python scripts/earth_roads_and_administrative_tiers.py --workbook /path/to/Polaris2026.xlsx --out output/earth_roads_and_administrative_tiers_20261203/results.json
python scripts/plot_earth_roads_and_administrative_tiers.py output/earth_roads_and_administrative_tiers_20261203
```

The repository contains aggregate counts and prediction scores. The workbook stays at its official source.
An independent workbook join and scikit-learn implementation reproduce the 96 held-out fits to within 0.000002 in log loss and Brier score. A separate run reproduced the aggregate JSON and the figure byte for byte.
