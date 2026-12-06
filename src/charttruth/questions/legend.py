from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData, compute_read_tolerance

LEGEND_TEMPLATES = (
    'In "{title}", what is the {y_title} of series "{series}" for {cat}?',
    'Using the legend in "{title}", read the value of "{series}" at {cat} ({y_title}).',
    'For {cat} in "{title}", what {y_title} does "{series}" show?',
)


def generate_legend_lookup(
    spec: ChartSpec,
    rng: random.Random,
    tick_step: float | None,
) -> GeneratedQuestion | None:
    if len(spec.series) < 2:
        return None
    s_idx = rng.randrange(len(spec.series))
    c_idx = rng.randrange(len(spec.categories))
    series = spec.series[s_idx]
    cat = spec.categories[c_idx]
    val = float(series.values[c_idx])
    tol = compute_read_tolerance(val, spec.data_labels, tick_step)
    if tol is None:
        return None
    tol_abs, tol_rel = tol
    p_idx = rng.randrange(len(LEGEND_TEMPLATES))
    text = LEGEND_TEMPLATES[p_idx].format(
        title=spec.title,
        y_title=spec.y_axis.title,
        series=series.name,
        cat=cat,
    )
    s_name = series.name

    def _recompute(measured: MeasuredData) -> float:
        return float(measured[s_name][cat])

    return GeneratedQuestion(
        question_type="LEGEND_LOOKUP",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="number",
        gold=val,
        tolerance=tol_abs,
        tolerance_rel=tol_rel,
        recompute_from_measured=_recompute,
        metadata={"series": s_name, "category": cat},
    )
