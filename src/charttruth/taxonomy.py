from __future__ import annotations

from typing import Any

from .grade import GradeOutcome, normalize_category
from .parse import parse_number_token


def classify_failure_mode(
    item: dict[str, Any],
    call: Any,
    grade_out: GradeOutcome,
) -> str:
    if grade_out.correct:
        return "CORRECT"
    if getattr(call, "refusal", False):
        return "REFUSAL"
    if getattr(call, "format_error", False):
        return "FORMAT_ERROR"

    ans_type = item["answer_type"]
    qtype = item["question_type"]
    pred = getattr(call, "parsed_answer", None)
    gold = item["gold"]
    diff = item.get("difficulty") or {}
    axis_mode = diff.get("axis", "linear_zero")
    cats: list[str] = list(item.get("categories") or [])

    if qtype == "INTEGRITY_TRUNC" and axis_mode == "truncated":
        return "TRUNCATION_IGNORED"

    if ans_type == "category" and pred is not None and cats:
        norm_cats = [normalize_category(c) for c in cats]
        p_norm = normalize_category(pred)
        g_norm = normalize_category(gold)
        if p_norm in norm_cats and g_norm in norm_cats:
            pi, gi = norm_cats.index(p_norm), norm_cats.index(g_norm)
            if abs(pi - gi) == 1:
                return "OFF_BY_ONE_CATEGORY"
            return "NEIGHBOR_CONFUSION"

    if ans_type == "number":
        p_num = parse_number_token(pred)
        try:
            g_num = float(gold)
        except (TypeError, ValueError):
            return "OTHER"
        if p_num is None:
            return "FORMAT_ERROR"
        if g_num != 0:
            ratio = abs(p_num / g_num)
            for factor in (0.01, 0.1, 10.0, 100.0):
                if abs(ratio - factor) <= 0.08 * factor:
                    return "SCALE_MISREAD"
            if abs(p_num - g_num) / abs(g_num) <= 0.05:
                return "ROUNDING_ONLY"
        if axis_mode == "truncated" and p_num < g_num * 0.7:
            return "TRUNCATION_IGNORED"
        if len(item.get("series_names") or []) > 1 and qtype == "LEGEND_LOOKUP":
            return "LEGEND_SWAP"
        if grade_out.rel_err is not None and grade_out.rel_err > 0.10:
            return "HALLUCINATED_VALUE"

    return "OTHER"
