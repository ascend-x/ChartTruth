from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData

COUNT_REF_TEMPLATES = (
    'In "{title}", how many categories exceed the dashed red reference line ({thresh})?',
    'Looking at "{title}", how many entries rise strictly above the dashed red threshold at {thresh}?',
    'Count how many {x_title_lower} values in "{title}" are greater than the red threshold line ({thresh}).',
)

COUNT_NUM_TEMPLATES = (
    'In "{title}", how many categories have a {y_title} greater than {thresh}?',
    'How many {x_title_lower} entries in "{title}" exceed {thresh} ({y_title})?',
    'Count the categories in "{title}" whose {y_title} is strictly above {thresh}.',
)


def generate_count_thresh(
    spec: ChartSpec,
    rng: random.Random,
    tick_step: float | None,
) -> GeneratedQuestion | None:
    if spec.chart_type == "sbar":
        return None
    series = spec.series[0]
    vals = list(series.values)
    lo = spec.y_axis.domain[0] if spec.y_axis.domain else min(0.0, min(vals))
    hi = spec.y_axis.domain[1] if spec.y_axis.domain else max(vals)
    span = max(hi - lo, 1e-6)

    thresh_val: float
    if spec.reference_line is not None:
        thresh_val = float(spec.reference_line)
        # Ensure every value is >= 3% of axis range away from threshold
        if any(abs(v - thresh_val) < 0.03 * span for v in vals):
            return None
        templates = COUNT_REF_TEMPLATES
    else:
        # Pick a clean threshold separated from all values by >= 4% of span (and >= tick_step/4)
        min_gap = max(0.04 * span, (tick_step or 0.0) * 0.25)
        picked: float | None = None
        for frac in (0.5, 0.4, 0.6, 0.35, 0.65, 0.45, 0.55):
            cand = round(lo + span * frac, 1)
            if all(abs(v - cand) >= min_gap for v in vals):
                picked = cand
                break
        if picked is None:
            return None
        thresh_val = picked
        templates = COUNT_NUM_TEMPLATES

    p_idx = rng.randrange(len(templates))
    text = templates[p_idx].format(
        title=spec.title,
        x_title_lower=spec.x_axis.title.lower(),
        y_title=spec.y_axis.title,
        thresh=thresh_val,
    )
    if len(spec.series) > 1:
        text = f'{text} (for series "{series.name}")'
    s_name = series.name
    gold = sum(1 for v in vals if v > thresh_val)

    def _recompute(measured: MeasuredData) -> int:
        return sum(1 for v in measured[s_name].values() if v > thresh_val)

    return GeneratedQuestion(
        question_type="COUNT_THRESH",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="count",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"series": s_name, "threshold": thresh_val, "operands": list(spec.categories)},
    )
