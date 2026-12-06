from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData

TREND_TEMPLATES = (
    'In "{title}", which {x_title_lower} marks the end of the largest single-step increase from the preceding {x_title_lower}?',
    'Moving left to right in "{title}", which {x_title_lower} shows the biggest upward jump over its immediate predecessor?',
    'Which {x_title_lower} in "{title}" has the largest positive increase compared to the {x_title_lower} immediately before it?',
)


def generate_trend_maxjump(
    spec: ChartSpec,
    rng: random.Random,
) -> GeneratedQuestion | None:
    if spec.chart_type not in ("line", "mline") or len(spec.categories) < 3:
        return None
    series = spec.series[0]
    vals = list(series.values)
    jumps = [(i, vals[i] - vals[i - 1]) for i in range(1, len(vals))]
    positive = [j for j in jumps if j[1] > 0]
    if not positive:
        return None
    ordered = sorted(jumps, key=lambda pair: pair[1], reverse=True)
    best_i, best_jump = ordered[0]
    second_jump = ordered[1][1] if len(ordered) > 1 else -1e9
    span = max(max(vals) - min(vals), 1e-6)
    if (best_jump - second_jump) / span < 0.05:
        return None

    p_idx = rng.randrange(len(TREND_TEMPLATES))
    text = TREND_TEMPLATES[p_idx].format(
        title=spec.title,
        x_title_lower=spec.x_axis.title.lower(),
    )
    if len(spec.series) > 1:
        text = f'{text} (for series "{series.name}")'
    s_name = series.name
    cats = list(spec.categories)
    gold = cats[best_i]

    def _recompute(measured: MeasuredData) -> str:
        m = measured[s_name]
        best_c = max(range(1, len(cats)), key=lambda idx: m[cats[idx]] - m[cats[idx - 1]])
        return cats[best_c]

    return GeneratedQuestion(
        question_type="TREND_MAXJUMP",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="category",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"series": s_name},
    )
