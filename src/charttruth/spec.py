from __future__ import annotations

import json
from hashlib import sha1
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

SCHEMA_VERSION = "2.0"


class AxisSpec(BaseModel):
    title: str
    scale: Literal["linear", "log"] = "linear"
    truncated: bool = False
    domain: tuple[float, float] | None = None
    number_format: str = ",.0f"

    @model_validator(mode="after")
    def _validate_axis(self) -> AxisSpec:
        if self.scale == "log" and self.truncated:
            raise ValueError("Log axis cannot set truncated=True")
        if self.domain is not None:
            lo, hi = self.domain
            if hi <= lo:
                raise ValueError(f"Axis domain upper bound {hi} must exceed lower bound {lo}")
            if self.scale == "log" and lo <= 0:
                raise ValueError(f"Log axis domain lower bound must be positive, got {lo}")
        return self


class Series(BaseModel):
    name: str
    values: list[float]
    x_values: list[float] | None = None


class DifficultyMeta(BaseModel):
    score: float
    n_items: int
    min_gap_level: float
    axis: Literal["linear_zero", "truncated", "log"]
    gridlines: bool
    data_labels: bool
    label_rotation: Literal[0, 45, 90]
    legend_similarity: Literal["none", "distinct", "similar", "near_gray"]
    distractors: int
    raster_tier: Literal["clean", "mild", "hard"]


class ChartSpec(BaseModel):
    schema_version: str = SCHEMA_VERSION
    spec_id: str
    chart_type: Literal["bar", "hbar", "gbar", "line", "scatter", "sbar", "mline"]
    context_id: str
    title: str
    categories: list[str]
    series: list[Series]
    x_axis: AxisSpec
    y_axis: AxisSpec
    gridlines: bool = True
    data_labels: bool = False
    label_rotation: Literal[0, 45, 90] = 0
    reference_line: float | None = None
    extra_reference_lines: list[float] = Field(default_factory=list)
    palette: list[str] = Field(default_factory=lambda: ["#2563eb", "#dc2626", "#16a34a", "#7c3aed"])
    font: str = "DejaVu Sans"
    size: tuple[int, int] = (640, 380)
    seed: int
    unit: str = ""
    difficulty: DifficultyMeta | None = None

    @model_validator(mode="after")
    def _validate_chart(self) -> ChartSpec:
        if len(self.categories) < 2:
            raise ValueError("ChartSpec requires at least 2 categories")
        if len(set(self.categories)) != len(self.categories):
            raise ValueError("Categories must be unique")
        if not self.series:
            raise ValueError("ChartSpec requires at least 1 series")
        n = len(self.categories)
        for s in self.series:
            if len(s.values) != n:
                raise ValueError(f"Series {s.name!r} has {len(s.values)} values, expected {n}")
            if s.x_values is not None and len(s.x_values) != n:
                raise ValueError(f"Series {s.name!r} has {len(s.x_values)} x_values, expected {n}")
            if self.y_axis.scale == "log" and any(v <= 0 for v in s.values):
                raise ValueError(f"Log y-axis requires positive values in series {s.name!r}")
            if self.x_axis.scale == "log" and s.x_values is not None and any(v <= 0 for v in s.x_values):
                raise ValueError(f"Log x-axis requires positive x_values in series {s.name!r}")
        if self.y_axis.domain is not None and self.chart_type != "sbar":
            lo, hi = self.y_axis.domain
            all_vals = [v for s in self.series for v in s.values]
            if min(all_vals) < lo - 1e-9 or max(all_vals) > hi + 1e-9:
                raise ValueError(
                    f"Series values [{min(all_vals)}, {max(all_vals)}] outside y_axis domain {self.y_axis.domain}"
                )
        if self.chart_type == "scatter":
            for s in self.series:
                if s.x_values is None:
                    raise ValueError("Scatter chart requires x_values on each series")
                if self.x_axis.domain is not None:
                    xlo, xhi = self.x_axis.domain
                    if min(s.x_values) < xlo - 1e-9 or max(s.x_values) > xhi + 1e-9:
                        raise ValueError(f"Scatter x_values outside x_axis domain {self.x_axis.domain}")
        return self

    def spec_hash(self) -> str:
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return sha1(payload.encode("utf-8")).hexdigest()


class VerifierReport(BaseModel):
    ok: bool
    reason: str = ""
    max_err_frac: float = 0.0
    r2: float = 1.0
    x_r2: float = 1.0
    tick_step: float | None = None
    raster_consistency_px: float | None = None


class QuestionItem(BaseModel):
    schema_version: str = SCHEMA_VERSION
    item_id: str
    group_id: str
    role: Literal["main", "probe", "metamorphic", "control"] = "main"
    control_type: str | None = None
    metamorphic_relation: str | None = None
    parent_item_id: str | None = None
    operand_role: str | None = None
    spec_id: str
    chart_type: str
    question_type: str
    paraphrase_idx: int = 0
    question: str
    answer_type: Literal["number", "category", "category_list", "bool", "count"]
    gold: Any
    tolerance: float | None = None
    tolerance_rel: float | None = None
    verified: bool = True
    categories: list[str] = Field(default_factory=list)
    series_names: list[str] = Field(default_factory=list)
    difficulty: dict[str, Any] = Field(default_factory=dict)
    image_path: str = ""
    image_sha256: str = ""
    svg_path: str = ""
    verifier: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)


class EvalResult(BaseModel):
    model: str
    item_id: str
    group_id: str
    role: str = "main"
    control_type: str | None = None
    metamorphic_relation: str | None = None
    parent_item_id: str | None = None
    operand_role: str | None = None
    spec_id: str
    chart_type: str
    question_type: str
    answer_type: str
    gold: Any
    raw_response: str = ""
    parsed_answer: Any = None
    confidence: float | None = None
    correct: bool = False
    rel_err: float | None = None
    lcs_score: float | None = None
    format_error: bool = False
    refusal: bool = False
    failure_mode: str = ""
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    prompt_variant: int = 0
    blind: bool = False
    mismatched: bool = False
    difficulty_score: float = 0.0
    raster_tier: str = "clean"
    axis_mode: str = "linear_zero"
    data_labels: bool = False
    n_items: int = 0
    min_gap_level: float = 0.0
    label_rotation: int = 0
    legend_similarity: str = "none"
    distractors: int = 0


def export_schemas(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for model_cls in (ChartSpec, QuestionItem, EvalResult, VerifierReport):
        schema_path = out_dir / f"{model_cls.__name__}.json"
        schema_path.write_text(
            json.dumps(model_cls.model_json_schema(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
