# Boat routes along the generated drainage network

The r71 boat graph previously connected adjoining large-channel cells and inferred the direction of flow from their distance to a basin mouth. On the staged atlas, 573 of its 1,702 walking-grid connections had no direct generated channel between the cells. It omitted 333 generated connections and inferred the opposite downstream direction at 61 crossings with an unambiguous direction. These counts compare direct connections. A pair without a direct channel may still be connected by a longer route.

![Old routing links and the corresponding generated river connections](../output/generated_boat_topology_20261203/generated_boat_topology.png)

Boat nodes now occupy native generated channel pixels. Each boat leg takes its length and downstream direction from the generated segment. Walking cells provide river access and landing points. Separate channels can share a walking cell without gaining a direct boat link. The existing land mask still limits river boarding and landing, including at the coast.

The raw and Earth-corrected staging packets both have 2,376 boat nodes and 2,352 downstream links. The audit verified river legs in the travel, trade, freight and administrative graph builders and checked that the runoff catchments and crossing footprints agree with the earlier build. Low-flow months still close upstream travel and halve downstream speed. The model assigns monthly flow from the coarser runoff catchment, which can include multiple native channels. The 200 m³/s class still determines candidate channels.

The [Roman corridor comparison](https://github.com/Anton2181/rotclimate/pull/10) tested proximity to large channels. Depth, obstructions, seasonal passage and historical landing sites still need independent validation. The downstream production atlas rebuild is pending.

To check both staged climates, run the audit against an atlas with a matched pair of generated-river Harvest packets and the associated winds and topography.

```sh
python -I scripts/audit_generated_boat_routes.py --atlas /path/to/staged/atlas --out /path/to/new/output
```

The [audit receipt](../output/generated_boat_topology_20261203/audit.json) records the generated-network identity, monthly edge counts, source hashes and figure identity.
