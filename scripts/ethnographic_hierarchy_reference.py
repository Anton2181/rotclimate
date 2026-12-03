"""Summarize the pinned D-PLACE EA033 hierarchy codes by settlement pattern."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

COMMIT = "5aa46eea62815daa283ac67cc757065a1b3be16e"
FILES = {"data.csv": "13485652f24cb6a0e835feaeccad49f6272b3e353fb1d909810041b5404ccd44",
         "codes.csv": "48e26b99a563fd6086685805162f0c972b097ddb463ca6d2e5af564de74bee6f"}
VARS = ("EA004", "EA005", "EA030", "EA033")


def summarize(folder):
    for name, digest in FILES.items():
        if sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} must match the pinned D-PLACE release")
    values = defaultdict(lambda: defaultdict(set))
    with (folder / "data.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            parameter = row["Var_ID"]
            if parameter in VARS:
                options = values[row["Soc_ID"]][parameter]
                code = row["Code_ID"].rsplit("-", 1)[-1]
                if code.isdigit():
                    options.add(int(code))
    groups = {name: Counter() for name in ("complete", "mobile_herding_above_agriculture", "permanent_settlement")}
    for row in values.values():
        if not all(len(row[key]) == 1 for key in VARS):
            continue
        herding, farming, settlement, hierarchy = (next(iter(row[key])) for key in VARS)
        groups["complete"][hierarchy] += 1
        if settlement in (1, 2) and herding > farming:
            groups["mobile_herding_above_agriculture"][hierarchy] += 1
        if settlement in (5, 6, 7, 8):
            groups["permanent_settlement"][hierarchy] += 1
    with (folder / "codes.csv").open(newline="", encoding="utf-8") as file:
        categories = {int(row["ord"]): row["Name"] for row in csv.DictReader(file)
                      if row["Var_ID"] == "EA033" and row["ord"] != "99"}
    return dict(source=f"https://github.com/D-PLACE/dplace-dataset-ea/tree/{COMMIT}/cldf", source_sha256=FILES,
                groups={group: {label: counts[key] for key, label in sorted(categories.items())}
                        for group, counts in groups.items()},
                incomplete_or_ambiguous=len(values) - groups["complete"].total())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.folder), indent=2))
