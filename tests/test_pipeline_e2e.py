from __future__ import annotations

import json

from charttruth.analyze import run_analysis
from charttruth.cli import _evaluate_impl
from charttruth.controls import run_controls
from charttruth.dataset import generate_dataset
from charttruth.report import write_report


def test_end_to_end_pipeline_smoke(tmp_path) -> None:
    data_dir = tmp_path / "data"
    results_dir = tmp_path / "results"
    report_dir = tmp_path / "report"

    manifest = generate_dataset("dev", data_dir, count=14, metamorphic_limit=10)
    assert manifest["verified_charts"] == 14
    assert manifest["total_items"] > 50

    summary = _evaluate_impl(data_dir, results_dir, ["oracle", "random", "first_option"])
    assert summary["oracle"]["accuracy"] == 1.0
    assert summary["random"]["accuracy"] < 0.65

    items = [json.loads(line) for line in (data_dir / "items.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ctrl = run_controls(
        items,
        models=["oracle", "random"],
        results_dir=results_dir,
        blind_limit=20,
        mismatched_limit=20,
        paraphrase_limit=10,
        data_dir=data_dir,
    )
    assert ctrl["blind"]["oracle"]["accuracy"] < 0.65

    analysis = run_analysis(results_dir=results_dir, report_dir=report_dir, data_dir=data_dir)
    assert (results_dir / "results.parquet").exists()
    assert "difficulty" in analysis["figures"]

    write_report(results_dir=results_dir, report_dir=report_dir)
    assert (report_dir / "index.html").exists()
    assert (report_dir / "FINDINGS.md").exists()
    assert (results_dir / "EVAL_CARD.md").exists()
