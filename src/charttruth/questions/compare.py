from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData

COMPARE_TEMPLATES = (
    'In "{title}", does {cat_a} have a higher {y_title} than {cat_b}?',
    'Comparing {cat_a} and {cat_b} in "{title}", is {cat_a} greater than {cat_b}?',
    'For {y_title} in "{title}", is {cat_a} strictly above {cat_b}?',
)


def generate_compare(
    spec: ChartSpec,
    rng: random.Random,
    min_gap: float,
) -> GeneratedQuestion | None:
    series = spec.series[0]
    vals = list(series.values)
    n = len(vals)
    # Find candidate pairs satisfying the relative gap guard
    pairs: list[tuple[int, int]] = []
    for i in range(n):
        for j in range(i + 1, n):
            gap = abs(vals[i] - vals[j]) / max(abs(vals[i]), abs(vals[j]), 1e-9)
            if gap >= max(0.5 * min_gap, 0.015):
                pairs.append((i, j))
    if not pairs:
        return None

    i, j = rng.choice(pairs)
    # Balance True / False ~50/50
    if rng.randrange(2) == 0:
        a, b = (i, j) if vals[i] > vals[j] else (j, i)
    else:
        a, b = (j, i) if vals[i] > vals[j] else (i, j)

    cat_a = spec.categories[a]
    cat_b = spec.categories[b]
    p_idx = rng.randrange(len(COMPARE_TEMPLATES))
    text = COMPARE_TEMPLATES[p_idx].format(
        title=spec.title,
        y_title=spec.y_axis.title,
        cat_a=cat_a,
        cat_b=cat_b,
    )
    if len(spec.series) > 1:
        text = f'{text} (in series "{series.name}")'
    s_name = series.name
    gold = bool(vals[a] > vals[b])

    def _recompute(measured: MeasuredData) -> bool:
        m = measured[s_name]
        return bool(m[cat_a] > m[cat_b])

    return GeneratedQuestion(
        question_type="COMPARE",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="bool",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"series": s_name, "operands": [cat_a, cat_b]},
    )
