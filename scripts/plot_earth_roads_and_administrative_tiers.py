"""Plot the Earth's road chronology audit and held-out comparisons."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

PAPER = "#f6f1e7"
INK = "#263932"
SUBTLE = "#4f5d58"
LOWER = "#21685e"
UPPER = "#904d65"
GRID = "#d8d1c5"


def score_gain(score, aggregate=False):
    if aggregate:
        score = {k: v["equal_region_weight"] for k, v in score["aggregate"].items()}
    return score["settlements_and_roads"]["log_loss"] - score["settlements"]["log_loss"]


def plot(folder):
    result = json.loads((folder / "results.json").read_text())
    date = result["chronology"]
    study = result["comparisons"]["direct"]["4"]
    scores = study["scores"]
    fig = plt.figure(figsize=(13.2, 8), facecolor=PAPER)
    fig.text(.05, .94, "Roads and administrative depth on Earth", fontsize=27, weight="bold", color=INK)
    fig.text(.05, .894, "Seshat Polaris 2026  /  A date audit and a geographic prediction test",
             fontsize=13.7, color=SUBTLE)
    fig.text(.05, .809, "Can the records establish the order?", fontsize=15, color=INK, weight="bold")
    for y, count, label in [
        (.734, date["polities"], "polities in the source workbook"),
        (.642, date["polities_with_both_variables_dated"], "have explicit dates for both variables"),
        (.550, date["polities_with_both_variables_usable"], "have usable dated records for both"),
        (.458, date["admin_thresholds"]["4"]["polities_with_road_adoption_window"],
         "have a dated road absence followed by a presence"),
    ]:
        fig.text(.05, y, f"{count:,}", fontsize=26, color=INK, weight="bold")
        fig.text(.148, y + .008, label, fontsize=11.2, color=SUBTLE)
    fig.text(.05, .357, "The road code includes roads built or\nmaintained by the polity.",
             fontsize=11.2, color=SUBTLE, linespacing=1.45)
    fig.text(.497, .809, "Does adding the road code improve prediction?", fontsize=15, color=INK, weight="bold")
    fig.text(.497, .769, f"Four or more administrative levels  /  {study['included']} polities",
             fontsize=11.1, color=SUBTLE)

    ax = fig.add_axes((.650, .282, .294, .431), facecolor=PAPER)
    names = list(scores["lower"]["folds"])
    positions = np.arange(len(names))
    lows = [score_gain(scores["lower"]["folds"][name]) for name in names]
    highs = [score_gain(scores["upper"]["folds"][name]) for name in names]
    for y, a, b in zip(positions, lows, highs):
        ax.plot((a, b), (y, y), color="#99958a", lw=1.4, zorder=2)
    ax.scatter(lows, positions, color=LOWER, s=48, zorder=3)
    ax.scatter(highs, positions, color=UPPER, marker="D", s=38, zorder=3)
    ax.axvline(0, color="#6e766e", lw=1.1)
    ax.set_xlim(-.255, .105)
    ax.set_yticks(positions, [f"{name} ({scores['lower']['folds'][name]['settlements']['n']})" for name in names],
                  color=INK, fontsize=10)
    ax.invert_yaxis()
    ax.set_xticks(np.arange(-.25, .101, .05))
    ax.tick_params(axis="both", length=0, labelcolor=INK, labelsize=10, pad=5)
    ax.set_xlabel("Change in held-out log loss · lower is better", color=INK, fontsize=10.4, labelpad=10)
    ax.grid(axis="x", color=GRID, lw=.7)
    for spine in ax.spines.values():
        spine.set_visible(False)

    handles = [
        Line2D([], [], linestyle="none", marker="o", markerfacecolor=LOWER, markeredgecolor=LOWER,
               label="Lower predictor bounds"),
        Line2D([], [], linestyle="none", marker="D", markerfacecolor=UPPER, markeredgecolor=UPPER,
               label="Upper predictor bounds"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.50, .152), ncol=2,
               fontsize=10.3, labelcolor=INK, frameon=False, handletextpad=.3)
    summary = scores["lower"]["aggregate"]
    without, with_road = (summary[model]["equal_region_weight"]["log_loss"]
                          for model in ("settlements", "settlements_and_roads"))
    fig.text(.05, .106, f"Equal-region log loss using lower bounds  ·  {without:.3f} with settlement data  →  {with_road:.3f} with roads added",
             fontsize=12, weight="bold", color=INK)
    fig.text(.05, .057, "Each comparison holds out a whole region. Population and settlement tiers are in both fits. Only direct road codes are shown.",
             fontsize=10.3, color=SUBTLE)
    fig.savefig(folder / "roads_and_administrative_tiers.png", dpi=145, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    plot(args.folder)
