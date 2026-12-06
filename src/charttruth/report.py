from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def write_report(results_dir: Path, report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    analysis_path = results_dir / "analysis.json"
    if not analysis_path.exists():
        raise FileNotFoundError(f"Missing {analysis_path}. Run `charttruth analyze` first.")
    analysis: dict[str, Any] = json.loads(analysis_path.read_text(encoding="utf-8"))

    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
    html_tmpl = env.get_template("report.html.j2")
    (report_dir / "index.html").write_text(html_tmpl.render(analysis=analysis), encoding="utf-8")

    eval_card_tmpl = env.get_template("eval_card.md.j2")
    (results_dir / "EVAL_CARD.md").write_text(eval_card_tmpl.render(analysis=analysis), encoding="utf-8")

    _write_findings_md(analysis, report_dir / "FINDINGS.md")


def _write_findings_md(analysis: dict[str, Any], out_path: Path) -> None:
    lines: list[str] = ["# Findings — ChartTruth v2", "", "## Headline", ""]
    for model, m in sorted(analysis.get("headline", {}).items()):
        lines.append(
            f"- **{model}**: {m['accuracy']:.1%} "
            f"(95% cluster CI [{m['ci_low']:.1%}, {m['ci_high']:.1%}], n={m['n']}, "
            f"format_err={m['format_error_rate']:.1%}, refusal={m['refusal_rate']:.1%}, "
            f"latency={m['mean_latency_ms']}ms, cost=${m['total_cost_usd']:.5f})"
        )

    lines += ["", "## Strengths", ""]
    for model, s_list in sorted(analysis.get("strengths", {}).items()):
        if not s_list:
            lines.append(f"- **{model}**: no slice >=90% with n>=10.")
        else:
            top = ", ".join(f"{s['slice']} ({s['accuracy']:.1%}, CI_lo={s['ci_low']:.1%}, n={s['n']})" for s in s_list[:5])
            lines.append(f"- **{model}**: {top}")

    lines += ["", "## Weaknesses & Difficulty Axes", ""]
    for model, slices in sorted(analysis.get("difficulty_slices", {}).items()):
        if model == "oracle":
            continue
        raster = slices.get("raster_tier", {})
        axis = slices.get("axis_mode", {})
        lines.append(
            f"- **{model}**: raster={ {k: v['accuracy'] for k, v in raster.items()} }, "
            f"axis={ {k: v['accuracy'] for k, v in axis.items()} }"
        )

    lines += ["", "## Perception vs Reasoning", ""]
    for model, d in sorted(analysis.get("decomposition", {}).items()):
        lines.append(
            f"- **{model}**: probe_acc={d['probe_accuracy']:.1%}, parent_acc={d['parent_accuracy']:.1%}, "
            f"gap={d['perception_reasoning_gap']:+.1%}, "
            f"PERCEPTION_ERROR={d['PERCEPTION_ERROR']}, ARITHMETIC_ERROR={d['ARITHMETIC_ERROR']}, LUCKY_CORRECT={d['LUCKY_CORRECT']}"
        )

    lines += ["", "## Robustness & Image Necessity", ""]
    blind = analysis.get("controls", {}).get("blind", {})
    mm = analysis.get("controls", {}).get("mismatched", {})
    meta = analysis.get("metamorphic", {})
    for model in sorted(analysis.get("headline", {}).keys()):
        b_info = blind.get(model, {})
        m_info = mm.get(model, {})
        mt_info = meta.get(model, {})
        b_str = f"{b_info['accuracy']:.1%} (n={b_info['n']})" if b_info.get("n", 0) > 0 else "N/A"
        m_str = f"{m_info['accuracy']:.1%} (n={m_info['n']})" if m_info.get("n", 0) > 0 else "N/A"
        mt_str = f"{mt_info['overall_consistency']:.1%} (n={mt_info['n']})" if mt_info.get("n", 0) > 0 else "N/A"
        lines.append(
            f"- **{model}**: blind={b_str}, mismatched={m_str}, metamorphic_consistency={mt_str}"
        )

    lines += ["", "## Calibration & Failure Modes", ""]
    for model, cal in sorted(analysis.get("calibration", {}).items()):
        tax = analysis.get("taxonomy", {}).get(model, {})
        lines.append(
            f"- **{model}**: ECE={cal['ece']:.4f}, overconfident_wrong={cal['overconfident_wrong_rate']:.1%}, modes={tax}"
        )

    manifest = analysis.get("manifest", {})
    lines += [
        "",
        "## Validation Summary",
        "",
        f"- Verified charts: {manifest.get('verified_charts', 'N/A')} / {manifest.get('requested_charts', 'N/A')}",
        f"- Max SVG geometry error: {manifest.get('max_svg_err_frac', 'N/A')}",
        f"- Max raster consistency error: {manifest.get('max_raster_consistency_px', 'N/A')} px",
        "",
        "## Limitations",
        "",
        "- Synthetic Vega-Lite charts across 7 chart types and English analyst templates.",
        "- Results reflect the evaluated model versions, seeds, and tolerance definitions recorded in `manifest.json` and `EVAL_CARD.md`.",
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
