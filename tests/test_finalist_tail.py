"""Verify the policy score and protect incomplete ensemble runs."""
from pathlib import Path
import json
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import finalist
import finalist_emulate
import ppe


def test_the_five_largest_regressions_include_scores_below_one_point_zero_three():
    ref = np.ones((8, 2))
    changes = np.array([1.13, 1.04, 1.029, 1.028, 1.027, 1.026, .8, .75])
    candidate = ref * changes[:, None]
    pool, regional = finalist.error_scores(candidate, ref)
    exact = pool + .25 * (.13 + .04 + .029 + .028 + .027) / 5
    assert finalist.finalist_score(pool, regional) == pytest.approx(exact)
    assert finalist.finalist_score(pool, regional[regional > 1.03]) < exact
    assert ppe.selection_scores({"policy": "v9"}, candidate, ref, [], set()) == pytest.approx(exact)
    assert finalist.harm_penalty([]) == 0.


def test_distinct_regional_reference_scales_preserve_pool_weights():
    reference = np.array([[.25, .6], [1., .4]])
    candidates = np.array([[[.5, .6], [.75, .4]], [[.25, .6], [1., .4]]])
    pool, regions = finalist.error_scores(candidates, reference)
    np.testing.assert_array_equal(pool, [1., 1.])
    np.testing.assert_allclose(regions, [[1.5, .875], [1., 1.]])
    np.testing.assert_allclose(finalist.finalist_score(pool, regions), [1.025, 1.])


def test_current_and_legacy_ppe_rankings_are_distinct():
    ref = np.ones((6, 2))
    cand = ref * np.array([1.1, 1.025, 1.025, 1.025, 1.025, .9])[:, None]
    names = list("abcdef")
    tags = dict.fromkeys(names, "one")
    reported = ppe.selection_scores({"policy": "v6"}, cand, ref, names, tags)
    expected = ppe.objective({"policy": "v6"}, *ppe.gate_terms(cand, ref, names, tags))
    assert reported == expected
    assert reported != ppe.selection_scores({"policy": "v9"}, cand, ref, names, tags)


def test_mixed_reference_is_rejected():
    records = [{"name": "a", "x": {"alpha": 2.}, "regions": {"site": [.9, .8, 1., 1.]}},
               {"name": "b", "x": {"alpha": 2.}, "regions": {"site": [.9, .8, 1., 1.1]}}]
    with pytest.raises(ValueError, match="different paired reference"):
        ppe.measurement_arrays({"knobs": {"alpha": [1., 3., "lin"]}}, records)


def test_preflight_leaves_the_ensemble_pending_on_missing_reference(tmp_path, monkeypatch):
    (tmp_path / "design.json").write_text(json.dumps([{"name": "candidate"}]))
    monkeypatch.setattr(ppe.R, "REF", tmp_path / "reference")
    monkeypatch.setattr(ppe.R, "REF_NAME", "r71")
    monkeypatch.setattr(ppe.R, "PARTS", {"dev31": None})
    with pytest.raises(SystemExit, match="No candidate attempted"):
        ppe.run({}, tmp_path)
    assert not (tmp_path / "results.jsonl").exists()


def test_emulator_reads_log_coordinates_and_reports_every_matched_region(tmp_path, monkeypatch):
    for name, value in (("x1", 10.), ("x2", 100.)):
        folder = tmp_path / "runs" / name
        folder.mkdir(parents=True)
        (folder / "candidate_params.json").write_text(json.dumps({"a": value}))
    ref = {f"site{i}": {"case_identity": str(i), "cells": 10,
                        "temperature": {"monthly_mae_C": 1.}, "rain": {"loss": 1.}} for i in range(8)}
    monkeypatch.setattr(finalist_emulate, "paired", lambda *_, **kw: (ref, ref))
    x, pool, regional, names = finalist_emulate.load_measurements({
        "reference_name": "ref", "out": str(tmp_path), "knobs": {"a": [1., 100., "log"]},
    })
    np.testing.assert_allclose(x[:, 0], [.5, 1.])
    assert len(names) == regional.shape[1] == 8
    np.testing.assert_allclose(finalist.finalist_score(pool, regional), [1., 1.])
