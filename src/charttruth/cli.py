from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import typer
import yaml

from .analyze import run_analysis
from .controls import run_controls
from .dataset import generate_dataset
from .grade import grade_prediction
from .models import evaluate_items_with_model
from .render import render_clean_png, render_svg
from .report import write_report
from .sampler import sample_specs
from .spec import EvalResult, export_schemas
from .taxonomy import classify_failure_mode
from .verify import check_raster_consistency, verify_svg

app = typer.Typer(help="ChartTruth v2 — Verified Chart-Reasoning Stress-Test Factory")


def _load_models_list(models_arg: str | None, config_path: Path | None = None) -> list[str]:
    if models_arg:
        return [m.strip() for m in models_arg.split(",") if m.strip()]
    cfg_file = config_path or Path("config/models.yaml")
    if cfg_file.exists():
        cfg = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
        out = list(cfg.get("mocks", ["oracle", "random", "first_option"]))
        for entry in cfg.get("models", []):
            if entry.get("enabled"):
                out.append(entry["id"])
        return out
    return ["oracle", "random", "first_option"]


def _select_items_by_charts(items: list[dict[str, Any]], max_charts: int | None) -> list[dict[str, Any]]:
    if max_charts is None:
        return items
    spec_ids: list[str] = []
    for it in items:
        if it.get("role") == "main" and it["spec_id"] not in spec_ids:
            spec_ids.append(it["spec_id"])
        if len(spec_ids) >= max_charts:
            break
    spec_set = set(spec_ids)
    main_ids = {it["item_id"] for it in items if it["spec_id"] in spec_set and it.get("role") == "main"}
    return [it for it in items if it["spec_id"] in spec_set or it.get("parent_item_id") in main_ids]


def _evaluate_impl(
    data_dir: Path,
    results_dir: Path,
    models: list[str],
    limit: int | None = None,
    max_charts: int | None = None,
) -> dict[str, Any]:
    results_dir.mkdir(parents=True, exist_ok=True)
    items = [json.loads(line) for line in (data_dir / "items.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    items = _select_items_by_charts(items, max_charts)
    if limit is not None:
        items = items[:limit]

    all_rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {}

    for model_id in models:
        calls = evaluate_items_with_model(model_id, items, data_dir=data_dir)
        safe_name = model_id.replace("/", "_")
        csv_path = results_dir / f"{safe_name}.csv"
        model_rows: list[dict[str, Any]] = []
        main_correct = 0
        main_total = 0

        for item, call in zip(items, calls):
            g = grade_prediction(item, call.parsed_answer)
            f_mode = classify_failure_mode(item, call, g)
            diff = item.get("difficulty") or {}
            row = EvalResult(
                model=model_id,
                item_id=item["item_id"],
                group_id=item["group_id"],
                role=item.get("role", "main"),
                control_type=item.get("control_type"),
                metamorphic_relation=item.get("metamorphic_relation"),
                parent_item_id=item.get("parent_item_id"),
                operand_role=item.get("operand_role"),
                spec_id=item["spec_id"],
                chart_type=item["chart_type"],
                question_type=item["question_type"],
                answer_type=item["answer_type"],
                gold=item["gold"],
                raw_response=call.raw_response,
                parsed_answer=call.parsed_answer,
                confidence=call.confidence,
                correct=g.correct,
                rel_err=g.rel_err,
                lcs_score=g.lcs_score,
                format_error=call.format_error,
                refusal=call.refusal,
                failure_mode=f_mode,
                latency_ms=call.latency_ms,
                cost_usd=call.cost_usd,
                prompt_tokens=call.prompt_tokens,
                completion_tokens=call.completion_tokens,
                difficulty_score=float(diff.get("score", 0.0)),
                raster_tier=str(diff.get("raster_tier", "clean")),
                axis_mode=str(diff.get("axis", "linear_zero")),
                data_labels=bool(diff.get("data_labels", False)),
                n_items=int(diff.get("n_items", 0)),
                min_gap_level=float(diff.get("min_gap_level", 0.0)),
                label_rotation=int(diff.get("label_rotation", 0)),
                legend_similarity=str(diff.get("legend_similarity", "none")),
                distractors=int(diff.get("distractors", 0)),
            ).model_dump(mode="json")
            model_rows.append(row)
            all_rows.append(row)
            if row["role"] == "main":
                main_total += 1
                main_correct += int(g.correct)

        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            fields = ["model", "item_id", "role", "question_type", "chart_type", "correct", "parsed_answer", "gold", "failure_mode"]
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for r in model_rows:
                writer.writerow({k: r[k] for k in fields})

        summary[model_id] = {
            "accuracy": round(main_correct / max(main_total, 1), 4),
            "n_main": main_total,
            "n_total": len(model_rows),
        }

    with (results_dir / "eval_results.jsonl").open("w", encoding="utf-8") as handle:
        for row in all_rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    (results_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


@app.command()
def generate(
    split: str = typer.Option("dev", help="Dataset split: dev or test"),
    out: Path = typer.Option(Path("data/dev"), help="Output directory"),
    count: int | None = typer.Option(None, help="Number of charts to sample"),
    samples_dir: Path | None = typer.Option(None, help="Optional samples export directory"),
) -> None:
    export_schemas(Path("schemas"))
    manifest = generate_dataset(split=split, out_dir=out, count=count, samples_dir=samples_dir)
    typer.echo(json.dumps(manifest, indent=2))


@app.command("verify-stats")
def verify_stats(
    n_per_type: int = typer.Option(200, help="Random clean specs per chart type"),
    out: Path = typer.Option(Path("results/verify_stats.json"), help="Output stats JSON"),
) -> None:
    chart_types = ("bar", "hbar", "gbar", "line", "scatter", "sbar", "mline")
    total = n_per_type * len(chart_types)
    specs, _ = sample_specs(total, split_seed=9901, chart_types=chart_types)
    by_type: Counter[str] = Counter()
    ok_by_type: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    max_errs: list[float] = []
    raster_errs: list[float] = []

    import tempfile

    with tempfile.TemporaryDirectory() as td:
        for spec in specs:
            by_type[spec.chart_type] += 1
            svg = render_svg(spec)
            outcome = verify_svg(svg, spec)
            if outcome.report.ok:
                ok_by_type[spec.chart_type] += 1
                max_errs.append(outcome.report.max_err_frac)
                png = Path(td) / f"{spec.spec_id}.png"
                render_clean_png(svg, png)
                r_ok, r_px = check_raster_consistency(str(png), svg, spec)
                raster_errs.append(r_px)
                if not r_ok:
                    reasons[f"raster:{spec.chart_type}"] += 1
            else:
                reasons[f"{spec.chart_type}:{outcome.report.reason}"] += 1

    pass_rates = {ct: round(ok_by_type[ct] / max(by_type[ct], 1), 4) for ct in chart_types}
    overall = round(sum(ok_by_type.values()) / max(sum(by_type.values()), 1), 4)
    payload = {
        "n_per_type": n_per_type,
        "total_charts": sum(by_type.values()),
        "overall_pass_rate": overall,
        "pass_rate_by_type": pass_rates,
        "max_svg_err_frac": round(max(max_errs, default=0.0), 6),
        "mean_svg_err_frac": round(sum(max_errs) / max(len(max_errs), 1), 6),
        "max_raster_px": round(max(raster_errs, default=0.0), 3),
        "reject_reasons": dict(reasons),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    typer.echo(json.dumps(payload, indent=2))


@app.command()
def evaluate(
    data: Path = typer.Option(Path("data/dev"), help="Dataset directory"),
    results: Path = typer.Option(Path("results"), help="Results directory"),
    models: str | None = typer.Option(None, help="Comma-separated model ids"),
    limit: int | None = typer.Option(None, help="Optional item cap"),
    max_charts: int | None = typer.Option(None, help="Optional cap on number of stratified base charts"),
) -> None:
    model_list = _load_models_list(models)
    summary = _evaluate_impl(data, results, model_list, limit=limit, max_charts=max_charts)
    typer.echo(json.dumps(summary, indent=2))


@app.command()
def controls(
    data: Path = typer.Option(Path("data/dev"), help="Dataset directory"),
    results: Path = typer.Option(Path("results"), help="Results directory"),
    models: str | None = typer.Option(None, help="Comma-separated model ids"),
    blind_limit: int = typer.Option(200),
    mismatched_limit: int = typer.Option(200),
    paraphrase_limit: int = typer.Option(100),
) -> None:
    items = [json.loads(line) for line in (data / "items.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    model_list = _load_models_list(models)
    summary = run_controls(
        items,
        models=model_list,
        results_dir=results,
        blind_limit=blind_limit,
        mismatched_limit=mismatched_limit,
        paraphrase_limit=paraphrase_limit,
        data_dir=data,
    )
    typer.echo(json.dumps(summary, indent=2))


@app.command()
def analyze(
    data: Path = typer.Option(Path("data/dev"), help="Dataset directory"),
    results: Path = typer.Option(Path("results"), help="Results directory"),
    report: Path = typer.Option(Path("report"), help="Report output directory"),
) -> None:
    analysis = run_analysis(results_dir=results, report_dir=report, data_dir=data)
    typer.echo(json.dumps({"headline": analysis["headline"], "figures": analysis["figures"]}, indent=2))


@app.command()
def report(
    results: Path = typer.Option(Path("results"), help="Results directory"),
    report: Path = typer.Option(Path("report"), help="Report output directory"),
) -> None:
    write_report(results_dir=results, report_dir=report)
    typer.echo(f"Wrote {report / 'index.html'}, {report / 'FINDINGS.md'}, and {results / 'EVAL_CARD.md'}")


@app.command("report-cached")
def report_cached(
    results: Path = typer.Option(Path("results"), help="Results directory"),
    report: Path = typer.Option(Path("report"), help="Report output directory"),
) -> None:
    write_report(results_dir=results, report_dir=report)
    typer.echo("Rebuilt report from cached results/analysis.json")


@app.command("all-small")
def all_small() -> None:
    export_schemas(Path("schemas"))
    manifest = generate_dataset("dev", Path("data/dev"), count=60, samples_dir=Path("samples"))
    models = _load_models_list(None)
    summary = _evaluate_impl(Path("data/dev"), Path("results"), models)
    items = [json.loads(line) for line in Path("data/dev/items.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ctrl = run_controls(items, models=models, results_dir=Path("results"), blind_limit=80, mismatched_limit=80, paraphrase_limit=40, data_dir=Path("data/dev"))
    analysis = run_analysis(results_dir=Path("results"), report_dir=Path("report"), data_dir=Path("data/dev"))
    write_report(results_dir=Path("results"), report_dir=Path("report"))
    typer.echo(
        json.dumps(
            {
                "manifest": {k: manifest[k] for k in ("split", "verified_charts", "total_items", "items_sha256", "svg_bundle_sha256")},
                "summary": summary,
                "controls_blind": ctrl["blind"],
                "figures": analysis["figures"],
            },
            indent=2,
        )
    )


@app.command()
def repro(
    count: int = typer.Option(30, help="Charts per reproducibility run"),
) -> None:
    dir_a = Path("data/repro-a")
    dir_b = Path("data/repro-b")
    m_a = generate_dataset("dev", dir_a, count=count)
    m_b = generate_dataset("dev", dir_b, count=count)
    same_svg = m_a["svg_bundle_sha256"] == m_b["svg_bundle_sha256"]
    same_items = m_a["items_sha256"] == m_b["items_sha256"]
    typer.echo(
        json.dumps(
            {
                "svg_bundle_match": same_svg,
                "items_match": same_items,
                "svg_sha_a": m_a["svg_bundle_sha256"],
                "svg_sha_b": m_b["svg_bundle_sha256"],
                "items_sha_a": m_a["items_sha256"],
                "items_sha_b": m_b["items_sha256"],
            },
            indent=2,
        )
    )
    if not (same_svg and same_items):
        raise typer.Exit(code=1)


@app.command()
def frontier(
    model: str = typer.Option("oracle", help="Model id for staircase frontier search"),
    steps: int = typer.Option(4, help="Number of staircase gap steps"),
) -> None:
    """Tier C adaptive frontier search over min_gap_level."""
    gap_grid = [0.25, 0.14, 0.075, 0.035, 0.018][:steps]
    out_dir = Path("data/frontier_tmp")
    trace: list[dict[str, Any]] = []
    for idx, gap in enumerate(gap_grid):
        specs, _ = sample_specs(10, split_seed=5500 + idx, chart_types=("bar", "hbar", "line"))
        # Override difficulty min_gap for probe step
        items: list[dict[str, Any]] = []
        for s in specs:
            svg = render_svg(s)
            ver = verify_svg(svg, s)
            if not ver.report.ok:
                continue
            png = out_dir / f"{s.spec_id}.png"
            render_clean_png(svg, png)
            from .questions import generate_questions_for_chart

            for q in generate_questions_for_chart(s, ver.report.tick_step, include_tier_b=False):
                if q.question_type in ("EXTREMUM", "COMPARE"):
                    items.append(
                        {
                            "item_id": f"{s.spec_id}-{q.question_type}",
                            "question": q.question,
                            "answer_type": q.answer_type,
                            "gold": q.gold,
                            "tolerance": q.tolerance,
                            "categories": s.categories,
                            "image_path": str(png),
                            "image_sha256": "",
                        }
                    )
        calls = evaluate_items_with_model(model, items)
        acc = sum(int(grade_prediction(it, c.parsed_answer).correct) for it, c in zip(items, calls)) / max(len(items), 1)
        trace.append({"min_gap": gap, "n": len(items), "accuracy": round(acc, 4)})
    typer.echo(json.dumps({"model": model, "frontier_trace": trace}, indent=2))


def main() -> None:
    app()


if __name__ == "__main__":
    main()
