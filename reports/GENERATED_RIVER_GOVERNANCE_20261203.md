# Food-supported staffing and state reach

The paired Release 3 atlas now shows where the modeled cereal supply supports staffs of named political actors, and how far those actors can reach by generated-river, land and sea travel. **Food-supported town staffing** also shows unaffiliated communities whose annual cereal rations reach the same threshold.

The build uses the adopted staffing rule of 150 people, including 100 institutional staff and 50 civilians, and the sliding-density town inventory. Named-state staffing requires a political affiliation in the staged roster. **Food-supported state reach** applies the Earth-tested P2 rule. It starts at staffed towns, extends to painted roads within two year-round days of them, and marks land within two days of the resulting network. The adopted geography rule distinguishes held land, enclosed territory with limited administration, and empty or desert pockets. The generated freshwater network and directional boat topology are shared with the settlement, trade and grain stages. [Earlier reach test](EARTH_CONTROL_20261106.md) · [Geography test](GEOGRAPHY_CONTROL_PLAN_20261107.md)

The Roman marketed-share scenario keeps all 1,019 raw and 1,049 Earth-corrected sites that would qualify by town population. The 10% marketed sensitivity leaves 1,010 raw and 1,049 Earth-corrected sites eligible. The Roman scenario also supplies the staffing ration level at 328 raw and 339 Earth-corrected unaffiliated towns, including all 318 raw and all 329 Earth-corrected proposals outside named claims. This is a food budget for a possible local institution. The model still needs evidence for the organization and persistence of those institutions.

The raw maps go from 68.28% of land held under the Roman marketed share to 68.03% at 10% marketed. The Earth-corrected maps show the same staffing sources and holdings under both scenarios, with 68.23% of land held. Many towns with a cereal shortfall still support the modeled institutional minimum because the threshold measures a small staff and civilian community.

The Earth validation tested reach and terrain rules under the earlier staffing inputs. The annual cereal staffing scenario is a transfer to the new roster. Local service capacity, transmission delays, storage, and the effects of bad harvests require additional modeling.

The pocket assignment now requires contact with the actor's directly held land. A separate island previously could pass the enclosure test simply because it touched neither a rival nor the edge of the map.

## Reproduce the staging atlas

Use the paired Release 3 grain stage as `$stage`, a fresh working folder as `$work`, and an unused destination as `$out`.

```sh
python -I scripts/stage_generated_river_governance.py --stage "$stage" --work "$work" --mode raw
python -I scripts/stage_generated_river_governance.py --stage "$stage" --work "$work" --mode corrected
python -I scripts/stage_generated_river_governance.py --stage "$stage" --work "$work" --out "$out"
node scripts/check_generated_river_stage.cjs "$out"
python -I scripts/plot_generated_river_governance.py "$out" "$out/output/generated_river_governance_20261203/governance_maps.png"
cp "$out/governance_receipt.json" "$out/output/generated_river_governance_20261203/"
```

In the atlas, look under **Political reach** for the food-supported layers. Both layers download the staffing table, with a row for each town under each cereal scenario and a separate town-population comparison.

[Raw and Earth-corrected maps](../output/generated_river_governance_20261203/governance_maps.png) · [Build receipt](../output/generated_river_governance_20261203/governance_receipt.json)
