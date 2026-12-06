from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData, compute_diff_tolerance

DIFF_TEMPLATES = (
    'In "{title}", by how much does the larger of {cat_a} and {cat_b} exceed the smaller ({y_title})?',
    'What is the absolute difference in {y_title} between {cat_a} and {cat_b} in "{title}"?',
    'In "{title}", how many {unit_label} separate {cat_a} and {cat_b}?',
)

RATIO_TEMPLATES = (
    'In "{title}", {cat_hi} is how many times {cat_lo} in {y_title}?',
    'What is the ratio of {cat_hi} to {cat_lo} for {y_title} in "{title}"?',
    'Divide {cat_hi} by {cat_lo} in "{title}" ({y_title}): what value do you get?',
)


def generate_compute_diff(
    spec: ChartSpec,
    rng: random.Random,
    tick_step: float | None,
) -> GeneratedQuestion | None:
    series = spec.series[0]
    vals = list(series.values)
    n = len(vals)
    candidates = [(i, j) for i in range(n) for j in range(i + 1, n) if abs(vals[i] - vals[j]) > 1e-6]
    rng.shuffle(candidates)
    for i, j in candidates:
        diff = round(abs(vals[i] - vals[j]), 4)
        tol = compute_diff_tolerance(diff, spec.data_labels, tick_step)
        if tol is None:
            continue
        tol_abs, tol_rel = tol
        cat_a, cat_b = spec.categories[i], spec.categories[j]
        p_idx = rng.randrange(len(DIFF_TEMPLATES))
        text = DIFF_TEMPLATES[p_idx].format(
            title=spec.title,
            cat_a=cat_a,
            cat_b=cat_b,
            y_title=spec.y_axis.title,
            unit_label=spec.unit or "units",
        )
        if len(spec.series) > 1:
            text = f'{text} (series "{series.name}")'
        s_name = series.name

        def _recompute(
            measured: MeasuredData,
            _s: str = s_name,
            _a: str = cat_a,
            _b: str = cat_b,
        ) -> float:
            m = measured[_s]
            return abs(float(m[_a]) - float(m[_b]))

        return GeneratedQuestion(
            question_type="COMPUTE_DIFF",
            paraphrase_idx=p_idx,
            question=text,
            answer_type="number",
            gold=diff,
            tolerance=tol_abs,
            tolerance_rel=tol_rel,
            recompute_from_measured=_recompute,
            metadata={"series": s_name, "operands": [cat_a, cat_b]},
        )
    return None


def generate_compute_ratio(
    spec: ChartSpec,
    rng: random.Random,
    tick_step: float | None,
) -> GeneratedQuestion | None:
    series = spec.series[0]
    vals = list(series.values)
    n = len(vals)
    candidates = [(i, j) for i in range(n) for j in range(i + 1, n) if vals[i] > 0 and vals[j] > 0]
    rng.shuffle(candidates)
    for i, j in candidates:
        hi_idx, lo_idx = (i, j) if vals[i] >= vals[j] else (j, i)
        v_hi, v_lo = vals[hi_idx], vals[lo_idx]
        if v_lo <= 1e-6:
            continue
        ratio = round(v_hi / v_lo, 4)
        base_tol = 0.05 * ratio
        tick_term = (tick_step / 4.0) / v_lo if (tick_step and not spec.data_labels) else 0.0
        tol_abs = max(base_tol, tick_term, 0.02)
        tol_rel = tol_abs / max(ratio, 1e-9)
        if tol_rel > 0.50:
            continue
        cat_hi, cat_lo = spec.categories[hi_idx], spec.categories[lo_idx]
        p_idx = rng.randrange(len(RATIO_TEMPLATES))
        text = RATIO_TEMPLATES[p_idx].format(
            title=spec.title,
            cat_hi=cat_hi,
            cat_lo=cat_lo,
            y_title=spec.y_axis.title,
        )
        if len(spec.series) > 1:
            text = f'{text} (series "{series.name}")'
        s_name = series.name

        def _recompute(
            measured: MeasuredData,
            _s: str = s_name,
            _hi: str = cat_hi,
            _lo: str = cat_lo,
        ) -> float:
            m = measured[_s]
            return float(m[_hi]) / max(float(m[_lo]), 1e-9)

        return GeneratedQuestion(
            question_type="COMPUTE_RATIO",
            paraphrase_idx=p_idx,
            question=text,
            answer_type="number",
            gold=ratio,
            tolerance=round(tol_abs, 6),
            tolerance_rel=round(tol_rel, 6),
            recompute_from_measured=_recompute,
            metadata={"series": s_name, "operands": [cat_hi, cat_lo]},
        )
    return None
