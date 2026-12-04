"""Protect prepared forcing identity in resume and paired Earth scores."""
import json

import numpy as np
import pytest

from scripts import benchmark_local as benchmark, gate_v3, ppe
from scripts.local_benchmark_protocol import ForcingMismatch, case_hash
from test_local_benchmark import setup_case


def test_resume_checks_atmospheric_forcing_missing_from_legacy_identity(tmp_path, monkeypatch):
    case, calls, job = setup_case(tmp_path, monkeypatch)
    case.grid.obs_omega = np.ones_like(case.obs_T)
    first = benchmark.one(job)
    assert first["forcing_inputs"]["obs_omega"]
    assert benchmark.one(job) == first
    legacy = case_hash(case)
    case.grid.obs_omega = None
    assert case_hash(case) == legacy
    with pytest.raises(ValueError, match=r"Prepared forcing differs: .*obs_omega"):
        benchmark.one(job)
    assert len(calls) == 1


def write_summary(path, receipt):
    path.mkdir(parents=True, exist_ok=True)
    row = dict(status="passed", numerics=dict(all_checks_passed=True), case_identity="same-grid", cells=130)
    if receipt is not None:
        row["forcing_inputs"] = receipt
    (path / "summary.json").write_text(json.dumps(dict(complete=True, regions={"test": row})))


def test_paired_scores_reject_changed_forcing_and_support_legacy_archives(tmp_path):
    reference, candidate = [tmp_path / name for name in ("r71_dev31", "candidate_dev31")]
    write_summary(reference, dict(obs_omega="a"))
    write_summary(candidate, dict(obs_omega=None))
    with pytest.raises(ValueError, match=r"Prepared forcing differs: test \(obs_omega\)"):
        gate_v3.paired(tmp_path, "r71", None, ["dev31"])
    write_summary(candidate, dict(obs_omega="a"))
    gate_v3.paired(tmp_path, "r71", None, ["dev31"], require_forcing=True)
    write_summary(reference, None)
    with pytest.raises(ValueError, match="Missing forcing receipt"):
        gate_v3.paired(tmp_path, "r71", None, ["dev31"], require_forcing=True)
    write_summary(candidate, None)
    gate_v3.paired(tmp_path, "r71", None, ["dev31"])


def test_different_forcing_does_not_consume_a_ppe_candidate(tmp_path, monkeypatch):
    (tmp_path / "design.json").write_text(json.dumps([{"name": "a", "x": {}, "wave": 1}]))
    write_summary(tmp_path / "r71_dev31", dict(obs_omega="a"))
    monkeypatch.setattr(ppe.R, "REF", tmp_path)
    monkeypatch.setattr(ppe.R, "REF_NAME", "r71")
    monkeypatch.setattr(ppe.R, "PARTS", {"dev31": None})
    monkeypatch.setattr(ppe, "base_params", lambda _: {})

    def wrong_forcing(*_, **kwargs):
        raise ForcingMismatch("Prepared forcing differs")

    monkeypatch.setattr(ppe.R, "evaluate", wrong_forcing)
    with pytest.raises(ForcingMismatch):
        ppe.run({"require_forcing_receipts": True}, tmp_path)
    assert not (tmp_path / "results.jsonl").exists()


def test_rebuild_audit_reads_spaced_archive_rows_and_checks_printed_precision():
    from scripts.rebuild_r71_reference import ARCHIVE, ARCHIVE_ROW, archive_audit

    archived = ARCHIVE_ROW.findall(ARCHIVE.read_text())
    assert len(archived) == 12
    rows = {
        name: {"temperature": {"monthly_mae_C": float(mae) + .001, "annual_bias_C": float(bias)},
               "rain": {"loss": float(loss) + .0002}}
        for name, mae, bias, loss in archived
    }
    assert all(row["match"] for row in archive_audit(rows).values())
    rows["bk_64n_19w"]["rain"]["loss"] += .001
    assert not archive_audit(rows)["bk_64n_19w"]["match"]
