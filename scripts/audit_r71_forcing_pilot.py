"""Audit the real Iceland forcing switch and export the rebuilt pilot profiles."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from local_benchmark_protocol import ForcingMismatch, case_hash, forcing_inputs, reusable, write_json
from rebuild_r71_reference import ARCHIVE, ARCHIVE_ROW, validate_part
from rotclimate import earth

BOXES = {"bk_64n_19w": "Iceland", "bk_68n_166e": "Kolyma coast"}
REGIONS = ROOT / "calibration/retired_d_20261129/regions.json"


def audit(pilot):
    rows = validate_part(pilot, list(BOXES))
    name = next(iter(BOXES))
    earth.REGIONS.update(json.loads(REGIONS.read_text()))
    case = earth.region_case(name, 56., 1100.)
    with patch.dict(os.environ, {"ROTCLIMATE_WITHHOLD": "obs_omega"}):
        withheld = earth.region_case(name, 56., 1100.)
    assert case.grid.obs_omega is not None and withheld.grid.obs_omega is None
    original = forcing_inputs(case)
    altered = forcing_inputs(withheld)
    assert altered == (original | {"obs_omega": None})
    row = rows[name]
    assert case_hash(case) == case_hash(withheld) == row["case_identity"]
    assert original == row["forcing_inputs"]
    position = pilot / "cases" / f"{name}.json"
    cells = pilot / "cells" / f"{name}.npz"
    assert reusable(position, row["identity"], row["case_identity"], cells, forcing=original) == row
    try:
        reusable(position, row["identity"], row["case_identity"], cells, forcing=altered)
    except ForcingMismatch as error:
        rejection = str(error).rsplit(" (", 1)[-1].rstrip(")")
    else:
        raise AssertionError("A different real forcing field should prevent reusing the Iceland case")
    assert rejection == "obs_omega"
    controls = {name: (mae, bias, loss) for name, mae, bias, loss in ARCHIVE_ROW.findall(ARCHIVE.read_text())
                if name in BOXES}
    metrics = {}
    for region, row in rows.items():
        mae, bias, loss = controls[region]
        expected = [float(mae), float(bias), float(loss)]
        measured = [row["temperature"]["monthly_mae_C"], row["temperature"]["annual_bias_C"], row["rain"]["loss"]]
        rounded = [round(measured[0], 2), round(measured[1], 2), round(measured[2], 3)]
        assert expected == rounded, f"{region} differs from the printed reference"
        comparison = dict(archived=expected, rebuilt=rounded, match=True)
        with np.load(pilot / "cells" / f"{region}.npz", allow_pickle=False) as g:
            monthly = {key: g[key].mean(1, dtype=np.float64).tolist() for key in ("To", "Ts", "Po", "Ps")}
        metrics[region] = dict(cells=row["cells"], monthly=monthly, forcing_inputs=row["forcing_inputs"],
                               temperature_mae_c=row["temperature"]["monthly_mae_C"], rainfall_loss=row["rain"]["loss"],
                               archive=comparison)
    return dict(control_regions=metrics, legacy_identity_equal=True, rejecting_field=rejection)


def plot(result, path):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 7), facecolor="#f7f2e8")
    fig.subplots_adjust(left=.095, right=.965, top=.785, bottom=.16, hspace=.45, wspace=.28)
    fig.text(.095, .945, "Rebuilding the r71 Earth climate reference", fontsize=24, weight="bold", color="#283934")
    fig.text(.095, .89, "Two development boxes used in the subpolar heat tests", fontsize=12, color="#51655e")
    months = np.arange(12)
    seasons = tuple("JFMAMJJASOND")
    for col, (name, label) in enumerate(BOXES.items()):
        row = result["control_regions"][name]
        series = row["monthly"]
        axes[0, col].set_title(f"{label} · {row['cells']} land cells", loc="left", fontsize=14, color="#283934", pad=10)
        for ax, metric, ylabel in ((axes[0, col], "T", "Mean air temperature, °C"),
                                  (axes[1, col], "P", "Mean rain, mm/month")):
            ax.set_facecolor("#f7f2e8")
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, pad=5, labelsize=10, colors="#51655e")
            ax.yaxis.grid(color="#e0d9ce", linewidth=.7)
            ax.set_axisbelow(True)
            ax.plot(months, series[metric + "o"], "-o", linewidth=1.8, markersize=3.0, color="#967553", label="WorldClim")
            ax.plot(months, series[metric + "s"], "-o", linewidth=2.1, markersize=3.0, color="#267b78", label="Rebuilt r71")
            ax.set(xticks=months, xticklabels=seasons, ylabel=ylabel, xlim=(-.18, 11.18))
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(.086, .058), labelcolor="#283934",
               ncol=2, frameon=False, handlelength=2.)
    fig.text(.095, .037, "WorldClim 2.1 monthly means, averaged over the same scored land cells.", fontsize=10, color="#51655e")
    fig.savefig(path, facecolor=fig.get_facecolor(), dpi=145)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = audit(args.pilot)
    write_json(args.out / "pilot_audit.json", result)
    plot(result, args.out / "r71_subpolar_pilot.png")


if __name__ == "__main__":
    main()
