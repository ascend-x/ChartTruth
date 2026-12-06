from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .parse import parse_bool_token, parse_number_token


@dataclass(frozen=True)
class GradeOutcome:
    correct: bool
    rel_err: float | None = None
    lcs_score: float | None = None


def normalize_category(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().casefold()
    text = re.sub(r'^[\s\.\'"`]+|[\s\.\'"`]+$', "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _lcs_length(a: list[str], b: list[str]) -> int:
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
    return dp[m][n]


def grade_prediction(item: dict[str, Any], prediction: Any) -> GradeOutcome:
    if prediction is None:
        return GradeOutcome(correct=False, rel_err=None, lcs_score=0.0 if item["answer_type"] == "category_list" else None)

    ans_type = item["answer_type"]
    gold = item["gold"]

    if ans_type == "bool":
        pred_b = parse_bool_token(prediction)
        if pred_b is None:
            return GradeOutcome(correct=False)
        return GradeOutcome(correct=(pred_b == bool(gold)))

    if ans_type == "count":
        pred_n = parse_number_token(prediction)
        if pred_n is None or abs(pred_n - round(pred_n)) > 1e-6:
            return GradeOutcome(correct=False)
        gold_i = int(gold)
        pred_i = int(round(pred_n))
        return GradeOutcome(
            correct=(pred_i == gold_i),
            rel_err=abs(pred_i - gold_i) / max(abs(gold_i), 1),
        )

    if ans_type == "number":
        pred_n = parse_number_token(prediction)
        if pred_n is None:
            return GradeOutcome(correct=False)
        gold_n = float(gold)
        tol_abs = item.get("tolerance")
        if tol_abs is None:
            tol_rel = float(item.get("tolerance_rel") or 0.02)
            tol_abs = tol_rel * max(abs(gold_n), 1e-9)
        rel_err = abs(pred_n - gold_n) / max(abs(gold_n), 1e-9)
        return GradeOutcome(correct=(abs(pred_n - gold_n) <= float(tol_abs) + 1e-9), rel_err=rel_err)

    if ans_type == "category":
        pred_c = normalize_category(prediction)
        gold_c = normalize_category(gold)
        return GradeOutcome(correct=(bool(pred_c) and pred_c == gold_c))

    if ans_type == "category_list":
        if not isinstance(prediction, list) or not isinstance(gold, list):
            return GradeOutcome(correct=False, lcs_score=0.0)
        pred_list = [normalize_category(x) for x in prediction]
        gold_list = [normalize_category(x) for x in gold]
        lcs = _lcs_length(pred_list, gold_list)
        denom = max(len(gold_list), len(pred_list), 1)
        return GradeOutcome(correct=(pred_list == gold_list), lcs_score=lcs / denom)

    return GradeOutcome(correct=False)


def grade(item: dict[str, Any], prediction: Any) -> bool:
    return grade_prediction(item, prediction).correct
