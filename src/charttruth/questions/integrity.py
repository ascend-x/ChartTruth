from __future__ import annotations

import random

from ..spec import ChartSpec
from .base import GeneratedQuestion, MeasuredData

TRUNC_TEMPLATES_VERT = (
    'In "{title}", does the vertical value axis start at zero?',
    'Check the y-axis baseline in "{title}": does the value scale begin at 0?',
    'Is the vertical axis of "{title}" zero-based (starting at 0)?',
)

TRUNC_TEMPLATES_HBAR = (
    'In "{title}", does the horizontal value axis start at zero?',
    'Check the x-axis baseline in "{title}": does the value scale begin at 0?',
    'Is the horizontal value axis of "{title}" zero-based (starting at 0)?',
)

LOG_TEMPLATES = (
    'In "{title}", is the {axis_name} axis on a logarithmic scale?',
    'Check the tick spacing on "{title}": does the {axis_name} axis use a log scale?',
    'Does "{title}" plot {y_title} using a logarithmic (rather than linear) scale?',
)


def generate_integrity_trunc(spec: ChartSpec, rng: random.Random) -> GeneratedQuestion | None:
    if spec.y_axis.scale == "log":
        return None
    templates = TRUNC_TEMPLATES_HBAR if spec.chart_type == "hbar" else TRUNC_TEMPLATES_VERT
    p_idx = rng.randrange(len(templates))
    text = templates[p_idx].format(title=spec.title)
    gold = not spec.y_axis.truncated

    def _recompute(_measured: MeasuredData) -> bool:
        return gold

    return GeneratedQuestion(
        question_type="INTEGRITY_TRUNC",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="bool",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"truncated": spec.y_axis.truncated},
    )


def generate_integrity_log(spec: ChartSpec, rng: random.Random) -> GeneratedQuestion | None:
    if spec.chart_type in ("hbar", "sbar"):
        return None
    axis_name = "vertical"
    p_idx = rng.randrange(len(LOG_TEMPLATES))
    text = LOG_TEMPLATES[p_idx].format(
        title=spec.title,
        axis_name=axis_name,
        y_title=spec.y_axis.title,
    )
    gold = spec.y_axis.scale == "log"

    def _recompute(_measured: MeasuredData) -> bool:
        return gold

    return GeneratedQuestion(
        question_type="INTEGRITY_LOG",
        paraphrase_idx=p_idx,
        question=text,
        answer_type="bool",
        gold=gold,
        tolerance=None,
        tolerance_rel=None,
        recompute_from_measured=_recompute,
        metadata={"scale": spec.y_axis.scale},
    )
