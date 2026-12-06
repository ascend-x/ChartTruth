from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..spec import ChartSpec

# MeasuredData maps series_name -> {category: measured_value}
MeasuredData = dict[str, dict[str, float]]


@dataclass(frozen=True)
class GeneratedQuestion:
    question_type: str
    paraphrase_idx: int
    question: str
    answer_type: str
    gold: Any
    tolerance: float | None
    tolerance_rel: float | None
    recompute_from_measured: Callable[[MeasuredData], Any]
    metadata: dict[str, Any]


def spec_as_measured_data(spec: ChartSpec) -> MeasuredData:
    out: MeasuredData = {}
    for s in spec.series:
        out[s.name] = {cat: float(val) for cat, val in zip(spec.categories, s.values)}
    return out


def compute_read_tolerance(
    value: float,
    data_labels: bool,
    tick_step: float | None,
) -> tuple[float, float] | None:
    """Return (tol_abs, tol_rel) or None if item exceeds 50% relative tolerance guard."""
    base_rel = 0.02 * abs(value)
    if data_labels or tick_step is None:
        tol_abs = max(base_rel, 1e-3)
    else:
        tol_abs = max(base_rel, tick_step / 4.0)
    tol_rel = tol_abs / max(abs(value), 1e-9)
    if tol_rel > 0.50:
        return None
    return (round(tol_abs, 6), round(tol_rel, 6))


def compute_diff_tolerance(
    diff: float,
    data_labels: bool,
    tick_step: float | None,
) -> tuple[float, float] | None:
    if diff <= 1e-9:
        return None
    base_rel = 0.05 * abs(diff)
    if data_labels or tick_step is None:
        tol_abs = max(base_rel, 1e-3)
    else:
        tol_abs = max(base_rel, tick_step / 4.0)
    tol_rel = tol_abs / max(abs(diff), 1e-9)
    if tol_rel > 0.50:
        return None
    return (round(tol_abs, 6), round(tol_rel, 6))


def dual_path_answers_match(
    gold_spec: Any,
    gold_measured: Any,
    answer_type: str,
    tolerance: float | None,
) -> bool:
    if gold_measured is None:
        return False
    if answer_type in ("bool", "count"):
        return bool(gold_spec == gold_measured)
    if answer_type == "category":
        return str(gold_spec).strip().casefold() == str(gold_measured).strip().casefold()
    if answer_type == "category_list":
        if not isinstance(gold_spec, list) or not isinstance(gold_measured, list):
            return False
        return [str(x).strip().casefold() for x in gold_spec] == [
            str(x).strip().casefold() for x in gold_measured
        ]
    if answer_type == "number":
        tol = float(tolerance or 0.01)
        return abs(float(gold_spec) - float(gold_measured)) <= tol + 1e-9
    return False
