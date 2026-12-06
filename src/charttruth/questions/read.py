from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData, compute_read_tolerance

READ_TEMPLATES = (
    'In "{title}", what is the {y_title} for {cat}?',
    'Read the chart "{title}": what value is shown for {cat} ({y_title})?',
    'For {cat} in "{title}", what is the {y_title}?',
)


def generate_read(
    spec: ChartSpec,
    rng: random.Random,
    tick_step: float | None,
) -> GeneratedQuestion | None:
    series = spec.series[0]
    idx = rng.randrange(len(spec.categories))
    cat = spec.categories[idx]
    val = float(series.values[idx])
    tol = compute_read_tolerance(val, spec.data_labels, tick_step)
    if tol is None:
        return None
    tol_abs, tol_rel = tol
    p_idx = rng.randrange(len(READ_TEMPLATES))
    text = READ_TEMPLATES[p_idx].format(
        title=spec.title,
        y_title=spec.y_axis.title,
        cat=cat,
    )
    if len(spec.series) > 1:
        text = f'{text} (for series "{series.name}")'
    s_name = series.name

    def _recompute(measured: MeasuredData) -> float:
        return float(measured[s_name][cat])

    return GeneratedQuestion(
        question_type="READ",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="number",
        gold=val,
        tolerance=tol_abs,
        tolerance_rel=tol_rel,
        recompute_from_measured=_recompute,
        metadata={"series": s_name, "category": cat},
    )
