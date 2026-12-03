"""Verify boat routing against generated drainage on staged Earth-fit packets."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from polity import administrative_hierarchy, administrative_world, freight_corridors, network, trade
from rotclimate.river_network import identity


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unordered_pairs(origins, destinations):
    return {tuple(sorted((int(a), int(b)))) for a, b in zip(origins, destinations) if a != b}


def compare_geometry(world, st):
    land = st["land"]
    channels = st["boat_channels"]
    a, b = channels.bank_cells[channels.origins], channels.bank_cells[channels.receivers]
    old_world = {name: value for name, value in world.items() if name != "generated_rivers"}
    legacy_statics = network.statics(old_world)
    for field in ("basin", "catchment"):
        np.testing.assert_array_equal(st[field], legacy_statics[field])
    legacy = network.river_legs(legacy_statics, np.ones(st["n_basins"] + 1), world["cell_km"])
    old_a, old_b = (legacy[3][legs - land.size] for legs in legacy[:2])
    old_pairs, actual_pairs = unordered_pairs(old_a, old_b), unordered_pairs(a, b)
    directions = set(zip(a, b))
    steps = st["steps"].ravel()
    reversed_directions = {(a, b) for a, b in directions if (b, a) not in directions and steps[a] < steps[b]}
    counts = dict(native_boat_nodes=len(channels.native_cells), native_downstream_edges=len(channels.origins),
                  native_channel_km=float(channels.length_km.sum()), walking_cells_with_boat_nodes=len(set(channels.bank_cells)),
                  legacy_cell_connections=len(old_pairs), generated_cell_connections=len(actual_pairs),
                  legacy_connections_without_direct_channel=len(old_pairs - actual_pairs),
                  true_connections_missing_from_legacy=len(actual_pairs - old_pairs),
                  legacy_reversed_direct_connections=len(reversed_directions))
    return counts, (old_pairs, actual_pairs)


def graph_block(graph, n_land, n_boats):
    return graph[n_land:n_land + n_boats, n_land:n_land + n_boats].tocsr()


def assert_legs(graph, st, legs):
    offset = st["land"].size
    src, dst, cost, cells = legs
    size = len(cells)
    expected = csr_matrix((cost, (src - offset, dst - offset)), shape=(size, size))
    built = graph_block(graph, offset, size)
    np.testing.assert_array_equal(expected.indptr, built.indptr)
    np.testing.assert_array_equal(expected.indices, built.indices)
    np.testing.assert_allclose(expected.data, built.data, rtol=0, atol=0)


def verify_views(inputs):
    world, st, climate = (inputs[name] for name in ("world", "statics", "climate"))
    args = (world, st, climate, 0, inputs["ports"], inputs["river_places"])
    cell_km = world["cell_km"]
    real = network.river_legs(st, climate["flow"][0], cell_km)
    priced = network.river_legs(st, climate["flow"][0], cell_km,
                                trade.ROAD_PER_KM / trade.RIVER_DOWN_PER_KM,
                                trade.ROAD_PER_KM / trade.RIVER_UP_PER_KM)
    assert_legs(network.month_network(*args).base, st, real)
    assert_legs(trade.cost_network(*args).base, st, priced)
    assert_legs(freight_corridors.month_freight_network(*args).base, st, priced)
    assert_legs(administrative_hierarchy.month_graph(*args)[0], st, real)
    return [len(network.river_legs(st, monthly, cell_km)[0]) for monthly in climate["flow"]]


def render(path, meta, land, channels, groups):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D

    h, w = land.shape
    width, height = meta["width"], meta["height"]
    legacy, actual = groups
    removed, restored = sorted(legacy - actual), sorted(actual - legacy)
    orange, teal, neutral = "#c45326", "#0b747b", "#546377"

    def cell_lines(pairs):
        linear = np.asarray(list(pairs), dtype=np.int64).reshape((-1, 2))
        y, x = np.divmod(linear, w)
        return np.stack((x, y), axis=-1)

    native_pairs = channels.native_cells[np.column_stack((channels.origins, channels.receivers))]
    y, x = np.divmod(native_pairs, width)
    native_lines = np.stack(((x + .5) * w / width - .5, (y + .5) * h / height - .5), axis=-1)
    removed_lines, restored_lines = cell_lines(removed), cell_lines(restored)
    evidence = np.concatenate((removed_lines, restored_lines)).reshape((-1, 2))
    scores = np.zeros(land.shape)
    np.add.at(scores, (evidence[:, 1], evidence[:, 0]), 1)
    ctr_y, ctr_x = np.unravel_index(ndi.uniform_filter(scores, size=34).argmax(), land.shape)
    half_size = 24
    fig = plt.figure(figsize=(12, 6), layout="constrained")
    layout = fig.add_gridspec(2, 2, width_ratios=(1.65, 1))
    whole, close_old, close_new = [fig.add_subplot(index) for index in (layout[:, 0], layout[0, 1], layout[1, 1])]
    for ax in (whole, close_old, close_new):
        ax.imshow(np.where(land, 1, 0), cmap=matplotlib.colors.ListedColormap(["#e8f1f5", "#e7e5d8"]))
        ax.set_axis_off()
    whole.add_collection(LineCollection(native_lines, colors=neutral, linewidths=.6))
    whole.add_collection(LineCollection(removed_lines, colors=orange, linewidths=1))
    whole.add_collection(LineCollection(restored_lines, colors=teal, linewidths=1))
    whole.add_patch(plt.Rectangle((ctr_x - half_size, ctr_y - half_size), 2 * half_size, 2 * half_size,
                                 linewidth=1.1, edgecolor="#172536", facecolor="none"))
    close_old.add_collection(LineCollection(cell_lines(sorted(legacy)), colors=neutral, linewidths=1))
    close_old.add_collection(LineCollection(removed_lines, colors=orange, linewidths=1.5))
    close_new.add_collection(LineCollection(native_lines, colors=neutral, linewidths=1))
    # Highlight the native edge responsible for each restored bank-to-bank connection.
    pairs = zip(channels.bank_cells[channels.origins], channels.bank_cells[channels.receivers])
    restored_set = set(restored)
    visible = np.array([tuple(sorted(pair)) in restored_set for pair in pairs])
    close_new.add_collection(LineCollection(native_lines[visible], colors=teal, linewidths=1.7))
    for ax in (close_old, close_new):
        ax.set_xlim(ctr_x - half_size, ctr_x + half_size)
        ax.set_ylim(ctr_y + half_size, ctr_y - half_size)
    whole.set_title("r71 overview")
    close_old.set_title("Detail · links inferred from neighbouring cells")
    close_new.set_title("Detail · links along generated segments")
    handles = [Line2D([0], [0], color=color, lw=2, label=label) for color, label in [
        (orange, f"{len(removed):,} old links without a direct channel"),
        (teal, f"{len(restored):,} generated crossings missed by the old graph"),
    ]]
    whole.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, -.18), frameon=False)
    fig.suptitle("Boat routing on the generated river network", fontsize=17, weight="bold")
    fig.savefig(path, dpi=165, facecolor="white")
    plt.close(fig)


def run(atlas, out):
    climates = {}
    for mode in ("raw", "corrected"):
        inputs, meta = administrative_world.audit_world(atlas, mode)
        world, st = inputs["world"], inputs["statics"]
        counts, groups = compare_geometry(world, st)
        climates[mode] = dict(geometry=counts, river_network=identity(meta),
                              monthly_directed_boat_legs=verify_views(inputs))
        if mode == "raw":
            map_inputs = meta, st["land"], st["boat_channels"], groups
    assert climates["raw"]["river_network"] == climates["corrected"]["river_network"]
    assert climates["raw"]["geometry"] == climates["corrected"]["geometry"]
    out.mkdir(parents=True, exist_ok=False)
    graphic = out / "generated_boat_topology.png"
    render(graphic, *map_inputs)
    sources = ("polity/transport.py", "polity/network.py", "polity/fields.py", "polity/economic_world.py",
               "polity/administrative_world.py", "polity/administrative_hierarchy.py", "polity/trade.py",
               "polity/freight_corridors.py", "rotclimate/river_network.py")
    receipt = dict(status="staged_generated_boat_geometry_verified_in_four_graph_builders",
                   atlas_sha256=sha(atlas / "data/atlas.json"), producer_sha256=sha(Path(__file__)),
                   sources_sha256={file: sha(ROOT / file) for file in sources},
                   climates=climates, unchanged_catchment_fields=True, figure_sha256=sha(graphic))
    (out / "audit.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.atlas, args.out)
