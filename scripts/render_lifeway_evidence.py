"""Refresh the atlas's forager evidence panel from the archived Earth study."""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "output/forager_binford_20261031/binford_lifeways.json"
PAGES = (ROOT / "atlas/index.html", ROOT / "atlases/earth_fit/index.html")
START = "<!-- BEGIN FORAGER LIFEWAY EVIDENCE -->"
END = "<!-- END FORAGER LIFEWAY EVIDENCE -->"


def build_panel(result):
    classes = ("hunting", "gathering", "fishing")
    confusion = result["confusion"]
    if (tuple(result["classes"]) != classes or len(confusion) != len(classes)
            or any(len(row) != len(classes) for row in confusion)
            or any(type(n) is not int or n < 0 for row in confusion for n in row)):
        raise ValueError("Unexpected archived lifeway confusion matrix")
    observed = [sum(row) for row in confusion]
    predicted = [sum(column) for column in zip(*confusion)]
    correct = [row[index] for index, row in enumerate(confusion)]
    total = sum(observed)
    if (total != result["n"] or total != sum(area["n"] for area in result["by_area"].values())
            or min(*observed, *predicted) <= 0
            or not math.isclose(sum(correct) / total, result["accuracy"])):
        raise ValueError("Archived lifeway totals disagree")

    rows = "\n".join(
        f'        <tr><th scope="row">{name.title()}</th>'
        f'<td>{hits / predictions:.0%} ({hits}/{predictions})</td>'
        f'<td>{hits / records:.0%} ({hits}/{records})</td></tr>'
        for name, hits, predictions, records in zip(classes, correct, predicted, observed)
    )
    return f'''    {START}
    <details class="card" id="forager-lifeway-evidence" hidden>
      <summary>Earth evidence for lifeway predictions</summary>
      <p>The model correctly classified {sum(correct)} of {total} recorded forager groups ({sum(correct) / total:.0%}).
        Each test predicts groups in a culture area left out of fitting.</p>
      <div class="harvest-table"><table>
        <caption>Dominant food source in the Earth benchmark</caption>
        <thead><tr><th scope="col">Lifeway</th><th scope="col">Predictions correct</th><th scope="col">Recorded groups identified</th></tr></thead>
        <tbody>
{rows}
        </tbody>
      </table></div>
      <p class="note">Paler colors show places where the model gives similar scores to different lifeways.
        The table summarizes accuracy across the Earth records. Estimating accuracy from the shading at a particular map location
        would require a separate validation study.</p>
    </details>
    {END}'''


def main(check):
    panel = build_panel(json.loads(SOURCE.read_text()))
    pattern = re.compile(r'^    ' + re.escape(START) + r'.*?^    ' + re.escape(END), re.S | re.M)
    for path in PAGES:
        original = path.read_text()
        updated, count = pattern.subn(lambda _: panel, original)
        if count != 1:
            raise ValueError(f"Expected one lifeway evidence panel in {path}")
        if check:
            if updated != original:
                raise ValueError(f"Lifeway evidence panel is stale in {path}")
        elif updated != original:
            path.write_text(updated)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check both atlas pages against the archived study")
    main(parser.parse_args().check)
