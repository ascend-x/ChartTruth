from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData

EXTREMUM_MAX_TEMPLATES = (
    'In "{title}", which {x_title} has the highest {y_title}?',
    'Looking at "{title}", which {x_title} reaches the maximum {y_title}?',
    'Which {x_title} shows the largest {y_title} in "{title}"?',
)

EXTREMUM_MIN_TEMPLATES = (
    'In "{title}", which {x_title} has the lowest {y_title}?',
    'Looking at "{title}", which {x_title} reaches the minimum {y_title}?',
    'Which {x_title} shows the smallest {y_title} in "{title}"?',
)


def generate_extremum(
    spec: ChartSpec,
    rng: random.Random,
    min_gap: float,
) -> GeneratedQuestion | None:
    series = spec.series[0]
    vals = list(series.values)
    ask_max = bool(rng.randrange(2) == 0)
    ordered = sorted(range(len(vals)), key=vals.__getitem__, reverse=ask_max)
    best_idx, second_idx = ordered[0], ordered[1]
    v_best, v_second = vals[best_idx], vals[second_idx]
    rel_gap = abs(v_best - v_second) / max(abs(v_best), abs(v_second), 1e-9)
    if rel_gap < max(0.5 * min_gap, 0.015):
        return None

    templates = EXTREMUM_MAX_TEMPLATES if ask_max else EXTREMUM_MIN_TEMPLATES
    p_idx = rng.randrange(len(templates))
    text = templates[p_idx].format(
        title=spec.title,
        x_title=spec.x_axis.title.lower(),
        y_title=spec.y_axis.title,
    )
    if len(spec.series) > 1:
        text = f'{text} (consider series "{series.name}")'
    s_name = series.name
    gold = spec.categories[best_idx]

    def _recompute(measured: MeasuredData) -> str:
        m = measured[s_name]
        return max(m, key=m.__getitem__) if ask_max else min(m, key=m.__getitem__)

    return GeneratedQuestion(
        question_type="EXTREMUM",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="category",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"series": s_name, "mode": "max" if ask_max else "min"},
    )
