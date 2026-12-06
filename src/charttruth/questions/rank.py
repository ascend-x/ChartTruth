from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData

RANK_TEMPLATES = (
    'In "{title}", list the top {k} categories by {y_title} from highest to lowest.',
    'Rank the {k} highest {x_title_lower} entries in "{title}" ({y_title}), highest first.',
    'Which {k} categories in "{title}" have the largest {y_title}, ordered from highest to lowest?',
)


def generate_rank_topk(
    spec: ChartSpec,
    rng: random.Random,
    min_gap: float,
    k: int = 3,
) -> GeneratedQuestion | None:
    if len(spec.categories) < k + 1:
        return None
    series = spec.series[0]
    vals = list(series.values)
    ordered = sorted(range(len(vals)), key=vals.__getitem__, reverse=True)
    for idx in range(k):
        v1 = vals[ordered[idx]]
        v2 = vals[ordered[idx + 1]]
        gap = abs(v1 - v2) / max(abs(v1), abs(v2), 1e-9)
        if gap < max(0.5 * min_gap, 0.015):
            return None

    p_idx = rng.randrange(len(RANK_TEMPLATES))
    text = RANK_TEMPLATES[p_idx].format(
        title=spec.title,
        k=k,
        y_title=spec.y_axis.title,
        x_title_lower=spec.x_axis.title.lower(),
    )
    if len(spec.series) > 1:
        text = f'{text} (series "{series.name}")'
    s_name = series.name
    gold = [spec.categories[i] for i in ordered[:k]]

    def _recompute(measured: MeasuredData) -> list[str]:
        m = measured[s_name]
        return sorted(m.keys(), key=m.__getitem__, reverse=True)[:k]

    return GeneratedQuestion(
        question_type="RANK_TOPK",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="category_list",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"series": s_name, "k": k},
    )
