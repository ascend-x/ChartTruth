from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData, dual_path_answers_match
from .compare import generate_compare
from .compute import generate_compute_diff, generate_compute_ratio
from .count import generate_count_thresh
from .extremum import generate_extremum
from .integrity import generate_integrity_log, generate_integrity_trunc
from .legend import generate_legend_lookup
from .rank import generate_rank_topk
from .read import generate_read
from .trend import generate_trend_maxjump


def generate_questions_for_chart(
    spec: ChartSpec,
    tick_step: float | None,
    include_tier_b: bool = True,
) -> list[GeneratedQuestion]:
    rng = random.Random(spec.seed + 7919)
    min_gap = spec.difficulty.min_gap_level if spec.difficulty else 0.05

    candidates: list[GeneratedQuestion | None] = [
        generate_read(spec, rng, tick_step),
        generate_extremum(spec, rng, min_gap),
        generate_compare(spec, rng, min_gap),
        generate_compute_diff(spec, rng, tick_step),
        generate_count_thresh(spec, rng, tick_step),
        generate_integrity_trunc(spec, rng),
        generate_legend_lookup(spec, rng, tick_step),
    ]
    if include_tier_b:
        candidates.extend(
            [
                generate_compute_ratio(spec, rng, tick_step),
                generate_trend_maxjump(spec, rng),
                generate_rank_topk(spec, rng, min_gap, k=3),
                generate_integrity_log(spec, rng),
            ]
        )

    return [q for q in candidates if q is not None]


__all__ = [
    "GeneratedQuestion",
    "MeasuredData",
    "dual_path_answers_match",
    "generate_questions_for_chart",
]
