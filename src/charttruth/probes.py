from __future__ import annotations

from typing import Any

from .questions.base import compute_read_tolerance
from .spec import ChartSpec, QuestionItem


def build_decomposition_probes(
    parent_item: QuestionItem,
    spec: ChartSpec,
    tick_step: float | None,
    operands: list[str],
    series_name: str,
) -> list[QuestionItem]:
    """Generate READ operand probes sharing group_id and parent_item_id for decomposition analysis."""
    if parent_item.question_type not in ("COMPUTE_DIFF", "COMPUTE_RATIO", "COMPARE", "COUNT_THRESH"):
        return []
    series = next((s for s in spec.series if s.name == series_name), spec.series[0])
    cat_to_val = dict(zip(spec.categories, series.values))

    probes: list[QuestionItem] = []
    # Cap COUNT_THRESH operand probes to at most 6 categories so dataset stays compact
    selected = operands[:6] if parent_item.question_type == "COUNT_THRESH" else operands
    for idx, cat in enumerate(selected):
        if cat not in cat_to_val:
            continue
        val = float(cat_to_val[cat])
        tol = compute_read_tolerance(val, spec.data_labels, tick_step)
        if tol is None:
            continue
        tol_abs, tol_rel = tol
        q_text = f'In "{spec.title}", what is the {spec.y_axis.title} for {cat}?'
        if len(spec.series) > 1:
            q_text = f'{q_text} (for series "{series.name}")'
        probes.append(
            QuestionItem(
                item_id=f"{parent_item.item_id}-probe-{idx}",
                group_id=parent_item.group_id,
                role="probe",
                parent_item_id=parent_item.item_id,
                operand_role=f"operand_{idx}",
                spec_id=parent_item.spec_id,
                chart_type=parent_item.chart_type,
                question_type="READ_PROBE",
                paraphrase_idx=0,
                question=q_text,
                answer_type="number",
                gold=val,
                tolerance=tol_abs,
                tolerance_rel=tol_rel,
                verified=True,
                categories=list(spec.categories),
                series_names=[s.name for s in spec.series],
                difficulty=dict(parent_item.difficulty),
                image_path=parent_item.image_path,
                image_sha256=parent_item.image_sha256,
                svg_path=parent_item.svg_path,
                verifier=dict(parent_item.verifier),
                provenance={**parent_item.provenance, "probe_of": parent_item.item_id},
            )
        )
    return probes


def classify_decomposition(
    parent_correct: bool,
    probe_corrects: list[bool],
) -> str:
    """Classify parent outcome given operand probe correctness."""
    if not probe_corrects:
        return "NO_PROBES"
    all_operands_ok = all(probe_corrects)
    if parent_correct and all_operands_ok:
        return "CONSISTENT_CORRECT"
    if parent_correct and not all_operands_ok:
        return "LUCKY_CORRECT"
    if not parent_correct and all_operands_ok:
        return "ARITHMETIC_ERROR"
    return "PERCEPTION_ERROR"


def compute_perception_reasoning_summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Summarize perception vs reasoning gap per model from parent + probe EvalResult dicts."""
    by_model: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_model.setdefault(str(r["model"]), []).append(r)

    summary: dict[str, dict[str, Any]] = {}
    for model, m_rows in by_model.items():
        probes_by_parent: dict[str, list[bool]] = {}
        for r in m_rows:
            if r.get("role") == "probe" and r.get("parent_item_id"):
                probes_by_parent.setdefault(str(r["parent_item_id"]), []).append(bool(r["correct"]))

        counts = {
            "CONSISTENT_CORRECT": 0,
            "LUCKY_CORRECT": 0,
            "ARITHMETIC_ERROR": 0,
            "PERCEPTION_ERROR": 0,
        }
        for r in m_rows:
            if r.get("role") != "main":
                continue
            p_list = probes_by_parent.get(str(r["item_id"]))
            if not p_list:
                continue
            cls = classify_decomposition(bool(r["correct"]), p_list)
            if cls in counts:
                counts[cls] += 1

        total = sum(counts.values())
        all_ok_parents = counts["CONSISTENT_CORRECT"] + counts["ARITHMETIC_ERROR"]
        probe_acc = (
            sum(int(ok) for p_list in probes_by_parent.values() for ok in p_list)
            / max(sum(len(p_list) for p_list in probes_by_parent.values()), 1)
        )
        parent_acc = (counts["CONSISTENT_CORRECT"] + counts["LUCKY_CORRECT"]) / max(total, 1)
        summary[model] = {
            **counts,
            "total_decomposed": total,
            "probe_accuracy": round(probe_acc, 4),
            "parent_accuracy": round(parent_acc, 4),
            "perception_reasoning_gap": round(probe_acc - parent_acc, 4),
            "reasoning_given_perception_acc": round(
                counts["CONSISTENT_CORRECT"] / max(all_ok_parents, 1), 4
            ),
        }
    return summary
