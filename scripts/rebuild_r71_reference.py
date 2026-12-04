"""Rebuild the W45 development reference in a new directory."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from benchmark_local import DEV31, DEV12_SPECS
from gate_v3 import EXCLUDED, load
from local_benchmark_protocol import file_hash, freeze, identity, write_json
from refit_e75 import PARTS
from rotclimate import earth

STUDY = ROOT / "calibration/forcing_receipts_20261204"
CAMPAIGN = ROOT / "calibration/ppe_20261123/plan_W45.json"
ARCHIVE = ROOT / "calibration/ppe_20261123/W44_records/screen_s20.txt"
PREPARED = (
    "frozen_sea_1deg.npz", "ncep_albedo_2deg.npz", "ncep_omega500_2p5.npz",
    "ncep_omega700.npz", "ncep_pw_2p5.npz", "ncep_rh500.npz", "ncep_slp_2p5.npz", "woa18_sst_1deg.npz",
)
ARCHIVE_ROW = re.compile(
    r"^ +([^ ]+) +s +[0-9.]+ +T +([0-9.]+)->[0-9.]+ +bias +([+-][0-9.]+)->[+-][0-9.]+ +Ploss +([0-9.]+)->[0-9.]+",
    re.MULTILINE,
)

FORCING_OVERRIDE_ENV = ("ROTCLIMATE_WORLD_LEGAL", "ROTCLIMATE_ANALOG_OBS", "ROTCLIMATE_WITHHOLD",
                        "ROTCLIMATE_MODEL_RAIN")


def archive_audit(rows):
    results = {}
    for name, mae, bias, loss in ARCHIVE_ROW.findall(ARCHIVE.read_text()):
        row = rows[name]
        measured = (row["temperature"]["monthly_mae_C"], row["temperature"]["annual_bias_C"], row["rain"]["loss"])
        archive = (mae, bias, loss)
        rounded = [f"{value:{sign}.{len(expected.rsplit('.', 1)[1])}f}"
                   for value, expected, sign in zip(measured, archive, ("", "+", ""))]
        results[name] = dict(archived=archive, rebuilt=rounded, match=all(float(a) == float(b) for a, b in zip(archive, rounded)))
    if not results:
        raise ValueError("No archived paired comparison rows found")
    return results


def validate_part(folder, names):
    rows = load(folder, require_forcing=True)
    summary = json.loads((folder / "summary.json").read_text())
    protocol = json.loads((folder / "protocol.json").read_text())
    run_id = identity(protocol)
    if set(rows) != set(names) or summary["identity"] != run_id or protocol["regions"] != names:
        raise ValueError(f"{folder} has the wrong scope or run identity")
    for name, row in rows.items():
        cell_path = folder / "cells" / f"{name}.npz"
        if row["identity"] != run_id or row["cells_sha256"] != file_hash(cell_path):
            raise ValueError(f"Unverified cell evidence: {cell_path}")
    return rows


def source_receipt(cache):
    raw = json.loads((STUDY / "sources.json").read_text())
    for name, expected in raw.items():
        path = (ROOT if name.startswith("calibration/") else cache) / name
        if file_hash(path) != expected:
            raise ValueError(f"Changed reference source: {name}")
    inputs = ROOT / "data/cache"
    for name, expected in raw.items():
        if name.startswith("calibration/"):
            continue
        path = inputs / ("earth/" if name.startswith("ncep/") else "") / name
        if path.resolve() != (cache / name).resolve() and file_hash(path) != expected:
            raise ValueError(f"The benchmark consumes a different reference input: {path}")
    return {name: file_hash(inputs / "earth" / name) for name in PREPARED}


def rebuild(output, cache, workers):
    if any(os.environ.get(key) for key in FORCING_OVERRIDE_ENV):
        raise ValueError("Remove forcing overrides before rebuilding the Earth reference")
    campaign = json.loads(CAMPAIGN.read_text())
    if output == (ROOT / campaign["reference"]).resolve():
        raise ValueError("Choose a separate output directory for the rebuilt reference")
    prepared = source_receipt(cache)
    # The first computation has higher precision than the persisted fetch.
    # Prepare it serially so every benchmark worker reads the same array.
    earth.pole_fetch(frozen=True)
    specs = {**PARTS, **campaign["extra_parts"]}
    definition_files = {p: ROOT / s if s else DEV12_SPECS for p, s in specs.items()}
    names = {p: [r for r in (list(json.loads(definition_files[p].read_text())) if s else DEV31) if r not in EXCLUDED]
             for p, s in specs.items()}
    expected = [n for members in names.values() for n in members]
    if len(expected) != 142 or len(set(expected)) != 142:
        raise ValueError("The rebuilt campaign requires the precise 142-region policy v9 scope")
    output.mkdir(parents=True, exist_ok=True)
    manifest = dict(rebuild_plan_sha256=file_hash(STUDY / "rebuild_plan.json"),
                    sources_sha256=file_hash(STUDY / "sources.json"),
                    campaign_sha256=file_hash(CAMPAIGN), prepared_cache_sha256=prepared,
                    producer_sha256=file_hash(Path(__file__)),
                    params_sha256=file_hash(ROOT / campaign["base"]),
                    parts={key: dict(specs_sha256=file_hash(definition_files[key]), regions=members)
                           for key, members in names.items()})
    protocol_path = output / "rebuild_protocol.json"
    if protocol_path.is_file():
        # Keep the original rebuild identity when resuming the same scientific inputs.
        original = json.loads(protocol_path.read_text())
        manifest["producer_sha256"] = original["producer_sha256"]
    input_id = freeze(protocol_path, manifest)
    rows, completed = {}, {}
    benchmark_sources = None
    for part, members in names.items():
        target = output / f"{campaign['reference_name']}_{part}"
        summary = target / "summary.json"
        if not summary.is_file() or json.loads(summary.read_text()).get("complete") is not True:
            command = [sys.executable, "-I", str(ROOT / "scripts/benchmark_local.py"),
                       "--fit", str(ROOT / campaign["base"]), "--cell-km", "56", "--pad-km", "1100",
                       "--workers", str(workers), "--out", str(target), "--regions", *members]
            if specs[part]:
                command += ["--region-specs", str(definition_files[part])]
            subprocess.run(command, cwd=ROOT, check=True)
        rows.update(validate_part(target, members))
        sources = json.loads((target / "protocol.json").read_text())["sources"]
        if benchmark_sources is None:
            benchmark_sources = sources
            for path, digest in benchmark_sources.items():
                if file_hash(ROOT / path) != digest:
                    raise ValueError(f"{target} used a different benchmark source: {path}")
        if sources != benchmark_sources:
            raise ValueError(f"{target} used different benchmark sources")
        completed[part] = dict(regions=len(members), summary_sha256=file_hash(summary))
        print(f"{part}: {len(members)} verified regions · {len(rows)}/142", flush=True)
    audits = archive_audit(rows)
    receipt = dict(reference=campaign["reference_name"], rebuilt_from_public_sources=True,
                   rebuild_identity=input_id, verified_by_sha256=file_hash(Path(__file__)),
                   parts=completed, regions=len(rows), archived_comparison=audits, archived_matches=sum(r["match"] for r in audits.values()))
    write_json(output / "rebuild_receipt.json", receipt)
    updated = dict(campaign, reference=str(output), out=str(output.parent / "W45-rebuilt"))
    write_json(output / "W45_rebuilt_reference_plan.json", updated)
    print(f"{len(rows)} verified regions. Archived comparisons: {receipt['archived_matches']}/{len(audits)} matched.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    rebuild(args.out.resolve(), args.source_root.resolve(), args.workers)


if __name__ == "__main__":
    main()
