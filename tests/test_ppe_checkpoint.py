"""Protect campaign checkpoint order and keep setup errors out of the score ledger."""
import json
import sys

import pytest

from scripts import ppe

R = ppe.R


def setup_runner(tmp_path, monkeypatch):
    cohort = {"site": dict(status="passed", numerics=dict(all_checks_passed=True))}
    folder = tmp_path / "r71_dev31"
    folder.mkdir()
    (folder / "summary.json").write_text(json.dumps(dict(complete=True, regions=cohort)))
    (tmp_path / "design.json").write_text(json.dumps([
        dict(name=name, x={"knob": i}, wave=1) for i, name in enumerate(("control", "candidate", "later"))
    ]))
    monkeypatch.setattr(ppe, "base_params", lambda _: {})
    monkeypatch.setattr(R, "REF", tmp_path)
    monkeypatch.setattr(R, "REF_NAME", "r71")
    monkeypatch.setattr(R, "PARTS", {"dev31": None})


def test_limit_resumes_next_point_and_preserves_order(tmp_path, monkeypatch):
    setup_runner(tmp_path, monkeypatch)
    evaluated = []

    def score(name, params, *, workers):
        evaluated.append((name, params["knob"], workers))

    monkeypatch.setattr(R, "evaluate", score)
    monkeypatch.setattr(ppe, "region_values", lambda *_, **kw: {})
    ppe.run({}, tmp_path, limit=1, workers=2)
    assert evaluated == [("control", 0, 2)]
    ppe.run({}, tmp_path, limit=1, workers=3)
    assert evaluated[-1] == ("candidate", 1, 3)
    assert [row["name"] for row in ppe.read_results(tmp_path)] == ["control", "candidate"]


def test_setup_error_stays_pending_and_certified_failure_is_recorded(tmp_path, monkeypatch):
    setup_runner(tmp_path, monkeypatch)

    def wrong_inputs(*_, **kw):
        raise RuntimeError("Missing benchmark input")

    monkeypatch.setattr(R, "evaluate", wrong_inputs)
    with pytest.raises(RuntimeError, match="Missing benchmark input"):
        ppe.run({}, tmp_path, limit=1)
    assert ppe.read_results(tmp_path) == []

    def numerical_failure(*_, **kw):
        raise R.NumericalCandidateFailure("Case failed its numerical check")

    monkeypatch.setattr(R, "evaluate", numerical_failure)
    ppe.run({}, tmp_path, limit=1)
    [result] = ppe.read_results(tmp_path)
    assert result["name"] == "control"
    assert result["ok"] is False
    assert "numerical check" in result["error"]


def test_subprocess_failure_requires_fresh_numerical_evidence(tmp_path):
    folder = tmp_path / "benchmark"
    summary = folder / "summary.json"
    executable = [sys.executable, "-c"]
    with pytest.raises(RuntimeError, match="exited with status 2"):
        R.run_part([*executable, "print('missing input'); raise SystemExit(2)"], folder)
    assert "missing input" in (folder / "benchmark.log").read_text()
    record = dict(complete=False, failures=["box"], regions={
        "box": dict(numerics=dict(all_checks_passed=False)),
    })
    program = f"from pathlib import Path; Path({str(summary)!r}).write_text({json.dumps(record)!r}); raise SystemExit(1)"
    with pytest.raises(R.NumericalCandidateFailure, match="checks failed in box"):
        R.run_part([*executable, program], folder)
    with pytest.raises(RuntimeError, match="exited with status 2"):
        R.run_part([*executable, "raise SystemExit(2)"], folder)


def test_resume_cannot_relabel_saved_candidate_parameters(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "OUT", tmp_path)
    folder = tmp_path / "control"
    folder.mkdir()
    params = folder / "candidate_params.json"
    params.write_text('{"subpolar_heat": 0.0}')
    with pytest.raises(ValueError, match="inputs changed"):
        R.evaluate("control", {"subpolar_heat": 10.})
    assert json.loads(params.read_text()) == {"subpolar_heat": 0.}


def test_resume_requires_the_saved_candidate_parameters(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "OUT", tmp_path)
    part = tmp_path / "candidate" / "candidate_dev31"
    part.mkdir(parents=True)
    (part / "protocol.json").write_text("{}")
    with pytest.raises(ValueError, match="have no saved candidate parameters"):
        R.evaluate("candidate", {"subpolar_heat": 10.})
