"""Export four footpath pace scenarios for each climate."""
from __future__ import annotations

import argparse
from pathlib import Path

from plot_settlement_derived_connectivity import catchment_board
from stage_footpath_pace_sensitivity import DIRECTORY, MODES, SCENARIOS, load


def export(stage, output):
    receipt = load(stage / "footpath_pace_sensitivity_receipt.json")
    output.mkdir(parents=True, exist_ok=True)
    for mode in MODES:
        climate = receipt["climates"][mode]
        uniform = climate["reference_cost"]["variants"]["uniform"]["min_pace"]
        catchment_board(stage, output / f"footpath_pace_{mode}.png", mode, receipt=climate, directory=DIRECTORY,
                        scenarios=SCENARIOS, title="Does faster walking in dense areas create larger hubs?",
                        footnote=("Uniform, half and full contrast have the same mean reference walking cost. "
                                  f"The uniform pace factor is {uniform:.3f}. Slope and weather still vary."))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.stage, args.out)
