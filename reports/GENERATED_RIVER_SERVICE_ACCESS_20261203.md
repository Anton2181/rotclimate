# Local access and recorded administrative replies

The paired Release 3 atlas presents **Potential local service access** and **Recorded administrative replies** on the generated-river transport graph. The local layer tests what the staffed town roster can reach. Its supplementary case adds unaffiliated towns whose annual cereal rations can support the same 150-person threshold. The affiliation evidence remains in the source roster.

The local views check both legs of a trip to the same town for each of the twelve model months, using the existing one-, two-, and four-day per-leg budgets. A different town can be reachable in each month. Purple indicates that adding the unaffiliated candidates gives year-round access. The population summary uses the conserved sliding-density roster. Rural people remain in their cells after resident transfers, and town residents are counted at their town. The rural column shows how much of the added coverage extends beyond the people assigned to those towns. These are potential journeys under fixed monthly weather, independent of queues, offices, or service capacity.

The administrative reply layer carries the recorded commandery and province assignments from the audited campaign inventory. The provincial reply follows the two directed travel legs between a provincial capital and its commandery seat. The capital reply adds the two legs between the imperial and provincial capitals. The map uses the longest monthly result, and the CSV gives the separate legs month by month. It also retains unresolved inventory rows. The transport graph uses generated tracks, ports, and downstream and upstream river travel. It models person travel under fixed monthly conditions and omits courier relays, processing delays, and institutional provisioning.

| Paired results | Raw climate | Earth-corrected climate |
| --- | ---: | ---: |
| Residents outside named claims with year-round access to affiliated staffed towns, two days each way | 690,139 | 669,875 |
| Additional residents outside named claims with year-round access when unaffiliated candidates are included | 7.95 million | 7.56 million |
| Rural residents within that added coverage | 6.23 million | 5.86 million |
| Median worst-month provincial reply among linked noncapital seats | 12.3 days | 12.2 days |
| Median worst-month capital reply via the province | 60.9 days | 61.0 days |

The recorded inventory lists 72 seats. Of the 70 linked seats, 69 lie outside the capital and have a route in every modeled month in both climates. Seven noncapital seats fit a 30-day capital reply in every modeled month. The CSV keeps the two unresolved seats visible as evidence gaps.

## Reproduce the staging atlas

Use the paired Release 3 governance stage as `$stage`, a fresh working folder as `$work`, and an unused destination as `$out`.

```sh
python -I scripts/stage_generated_river_service_access.py --stage "$stage" --work "$work" --mode raw
python -I scripts/stage_generated_river_service_access.py --stage "$stage" --work "$work" --mode corrected
python -I scripts/stage_generated_river_service_access.py --stage "$stage" --work "$work" --out "$out"
node scripts/check_generated_river_stage.cjs "$out"
python -I scripts/plot_generated_river_service_access.py "$out" "$out/output/generated_river_service_access_20261203"
cp "$out/service_access_receipt.json" "$out/output/generated_river_service_access_20261203/"
```

In the atlas, look under **Administration** for both layers. Staff hours, service capacity, actual roles of unaffiliated settlements, and mobility remain open.

[Potential local service access](../output/generated_river_service_access_20261203/local_service_access.png) · [Recorded administrative replies](../output/generated_river_service_access_20261203/recorded_administrative_replies.png) · [Build receipt](../output/generated_river_service_access_20261203/service_access_receipt.json)
