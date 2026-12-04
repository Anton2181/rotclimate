"""Score and plot the first measured W45 refit point."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from audit_w45_control import PLAN, audit
from finalist import error_scores, objective, policy_errors
from gate_v3 import paired
from local_benchmark_protocol import file_hash, write_json
from ppe import base_params, read_design, read_results
from refit_e75 import PARTS
from rotclimate import earth

CHECKPOINT = ROOT / "calibration/w45_neutral_control_20261204/first_candidate_plan.json"
PAPER = "#f7f2e8"
INK = "#263934"
TICKS = "#52625e"
CONTROLS = {"bk_64n_19w": "Iceland", "bk_68n_166e": "Kolyma coast"}
SITE_NAMES = CONTROLS | {"bk_67n_35w": "SE Greenland", "nova_scotia": "Nova Scotia"}


def report(plan_path):
    control = audit(plan_path)
    if control["identical_cell_packets"] != 142:
        raise ValueError("The first candidate report requires a verified neutral control")
    plan = json.loads(plan_path.read_text())
    out = ROOT / plan["out"]
    design = read_design(out)
    first = design[1]
    if first["name"] != "w1_000":
        raise ValueError("The first refit point must be the declared w1_000")
    record = next(row for row in read_results(out) if row["name"] == first["name"])
    if not record["ok"] or record["x"] != first["x"]:
        raise ValueError("The first candidate has no matching measured result")
    folder = out / "runs" / first["name"]
    params = folder / "candidate_params.json"
    if json.loads(params.read_text()) != (base_params(plan) | first["x"]):
        raise ValueError("The first measured parameters differ from the defined design point")
    parts = dict(PARTS) | plan["extra_parts"]
    ref, candidate = paired(folder, plan["reference_name"], None, parts, require_forcing=True)
    names = sorted(ref)
    if len(names) != 142 or record["regions"].keys() != ref.keys():
        raise ValueError("The checkpoint must measure the whole W45 development pool")
    expected = policy_errors(ref, names)
    actual = policy_errors(candidate, names)
    np.testing.assert_array_equal(np.column_stack((actual, expected)), [record["regions"][name] for name in names])
    _, regional = error_scores(actual, expected)
    specs = {}
    for part in parts:
        protocol = json.loads((folder / f"candidate_{part}" / "protocol.json").read_text())
        specs.update(protocol["region_specs"])
    evaluation = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/gate_v3.py"),
                                 "dev6", str(folder), plan["reference_name"]], stdout=subprocess.PIPE, text=True)
    gate = json.loads((folder / "v3_dev6.json").read_text())
    if evaluation.returncode != (0 if gate["passes"] else 1):
        raise RuntimeError("The candidate development gate could not be verified")
    rows = {}
    for name, value in zip(names, regional):
        rows[name] = dict(lat=specs[name]["lat0"], lon=specs[name]["lon0"], regional_score=float(value),
                          temperature_mae_c=[ref[name]["temperature"]["monthly_mae_C"],
                                             candidate[name]["temperature"]["monthly_mae_C"]],
                          rain_loss=[ref[name]["rain"]["loss"], candidate[name]["rain"]["loss"]])
    return dict(checkpoint_protocol_sha256=file_hash(CHECKPOINT), campaign_plan_sha256=file_hash(plan_path),
                design_sha256=control["design_sha256"], params_sha256=file_hash(params),
                point=first, neutral_control=control,
                development_gate=gate, finalist=objective(folder, plan["reference_name"]), regions=rows)


def label(name, row):
    if name in SITE_NAMES:
        return SITE_NAMES[name]
    return f"{abs(row['lat']):.1f}°{'N' if row['lat'] >= 0 else 'S'}, {abs(row['lon']):.1f}°{'E' if row['lon'] >= 0 else 'W'}"


def plot(evidence, output):
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, ListedColormap, TwoSlopeNorm
    from matplotlib.ticker import PercentFormatter

    rows = evidence["regions"]
    scores = np.array([v["regional_score"] - 1. for v in rows.values()])
    spread = max(.01, np.abs(scores).max())
    lon = np.array([v["lon"] for v in rows.values()])
    lat = np.array([v["lat"] for v in rows.values()])
    scale = TwoSlopeNorm(vmin=-spread, vcenter=0., vmax=spread)
    ramp = LinearSegmentedColormap.from_list("regional_error", ["#176b83", "#edeee7", "#bc514f"])
    shade = ListedColormap(["#e9edf0", "#e7dcc8"])
    fig, (map_ax, bar_ax) = plt.subplots(1, 2, figsize=(14.5, 6), facecolor=PAPER,
                                       gridspec_kw={"width_ratios": [1.9, 1.]})
    fig.subplots_adjust(left=.06, right=.97, top=.76, bottom=.22, wspace=.37)
    fig.text(.06, .928, "Iceland subpolar heat · first W45 candidate", color=INK, fontsize=25, weight="bold")
    fig.text(.06, .861, "142 Earth development regions compared with the verified neutral r71 run",
             color=TICKS, fontsize=12.8)
    for ax in (map_ax, bar_ax):
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6, labelsize=10, colors=TICKS)
    mask = np.isfinite(earth._wc("elev")).reshape(360, 6, 720, 6).mean((1, 3)) >= .5
    map_ax.imshow(mask, cmap=shade, vmin=0, vmax=1, extent=(-180, 180, -90, 90), interpolation="nearest", aspect="auto")
    order = np.argsort(np.abs(scores))
    dots = map_ax.scatter(lon[order], lat[order], c=scores[order], cmap=ramp, norm=scale,
                          s=25, edgecolors="#5c675e", linewidths=.35, zorder=2)
    for name in CONTROLS:
        row = rows[name]
        map_ax.scatter(row["lon"], row["lat"], s=77, facecolors="none", edgecolors=INK, linewidths=1., zorder=3)
    map_ax.set(xlim=(-180, 180), ylim=(-60, 85), xticks=[], yticks=[])
    map_ax.set_title("Regional change in combined error", color=INK, fontsize=14, loc="left", pad=10)
    legend = fig.add_axes((.142, .145, .29, .022))
    key = fig.colorbar(dots, cax=legend, orientation="horizontal", ticks=(-spread, 0., spread), format=PercentFormatter(1.))
    key.outline.set_visible(False)
    key.ax.tick_params(length=0, colors=TICKS, labelsize=10)
    fig.text(.06, .045, "Blue · lower regional error     Red · higher regional error     Rings · Iceland and Kolyma",
             color=TICKS, fontsize=10.4)

    entries = [name for name, score in evidence["finalist"]["worst"][:2] if score > 1.]
    entries.extend(name for name in CONTROLS if name not in entries)
    change = np.array([rows[name]["regional_score"] - 1. for name in entries])
    y = np.arange(len(change))
    bar_ax.barh(y, change, color=[ramp(scale(value)) for value in change],
                edgecolor="#77796f", linewidth=.3, height=.54)
    bar_ax.axvline(0., color="#978c7a", linewidth=.9)
    bar_ax.set(yticks=y, yticklabels=[label(name, rows[name]) for name in entries])
    bar_ax.set_xlim(min(0., float(change.min())) - spread * .12, max(0., float(change.max())) + spread * .2)
    bar_ax.invert_yaxis()
    bar_ax.xaxis.set_major_formatter(PercentFormatter(1.))
    bar_ax.set_title("Largest regressions and two controls", color=INK, fontsize=13.8, loc="left", pad=10)
    bar_ax.xaxis.grid(color="#e0d9ce", linewidth=.7)
    bar_ax.set_axisbelow(True)
    fig.savefig(output, dpi=145, facecolor=PAPER)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence = report(args.plan)
    args.out.mkdir(parents=True, exist_ok=True)
    write_json(args.out / "first_candidate.json", evidence)
    plot(evidence, args.out / "w45_first_candidate.png")


if __name__ == "__main__":
    main()
