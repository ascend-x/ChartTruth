from __future__ import annotations

import hashlib
import math
import random
from collections import Counter
from typing import Any

from .contexts import ContextDomain, load_contexts
from .spec import AxisSpec, ChartSpec, DifficultyMeta, Series

PALETTES: dict[str, list[str]] = {
    "distinct": ["#2563eb", "#dc2626", "#16a34a", "#d97706"],
    "similar": ["#1d4ed8", "#2563eb", "#0284c7", "#0ea5e9"],
    "near_gray": ["#374151", "#6b7280", "#9ca3af", "#4b5563"],
}

N_ITEMS_BANDS: list[tuple[int, int]] = [(3, 5), (6, 8), (9, 12), (13, 18)]
GAP_LEVELS: list[float] = [0.25, 0.14, 0.075, 0.035]
AXIS_MODES: list[str] = ["linear_zero", "truncated", "log"]
ROTATIONS: list[int] = [0, 45, 90]
LEGEND_MODES: list[str] = ["distinct", "similar", "near_gray"]
DISTRACTOR_LEVELS: list[int] = [0, 1, 3]
RASTER_TIERS: list[str] = ["clean", "mild", "hard"]

SERIES_NAMES: list[str] = ["Q1 Actual", "Q2 Actual", "Q3 Target", "Q4 Forecast"]


def compute_composite_difficulty(
    n_items_band_idx: int,
    gap_idx: int,
    axis_mode: str,
    data_labels: bool,
    rotation_idx: int,
    legend_mode: str,
    distractors_idx: int,
    raster_idx: int,
) -> float:
    axis_idx = {"linear_zero": 0, "truncated": 1, "log": 2}[axis_mode]
    legend_idx = {"none": 0, "distinct": 0, "similar": 1, "near_gray": 2}[legend_mode]
    labels_lvl = 0.0 if data_labels else 1.0
    score = (
        0.20 * (n_items_band_idx / 3.0)
        + 0.25 * (gap_idx / 3.0)
        + 0.15 * (axis_idx / 2.0)
        + 0.15 * labels_lvl
        + 0.05 * (rotation_idx / 2.0)
        + 0.10 * (legend_idx / 2.0)
        + 0.05 * (distractors_idx / 2.0)
        + 0.05 * (raster_idx / 2.0)
    )
    return round(float(score), 4)


def _construct_values(
    rng: random.Random,
    n: int,
    lo_bound: float,
    hi_bound: float,
    min_gap: float,
    is_log: bool,
) -> list[float]:
    span = hi_bound - lo_bound
    base_hi = rng.uniform(lo_bound + 0.55 * span, hi_bound * 0.92)
    if is_log:
        base_hi = rng.uniform(lo_bound * 4.0, hi_bound * 0.85)
    pair_lo = base_hi / (1.0 + min_gap * rng.uniform(1.02, 1.18))
    pair_lo = max(lo_bound * (1.05 if is_log else 1.0), pair_lo)
    vals = [base_hi, pair_lo]

    min_sep = max(abs(base_hi - pair_lo) * 0.85, 0.03 * span if not is_log else pair_lo * 0.05)
    attempts = 0
    while len(vals) < n and attempts < 200:
        attempts += 1
        if is_log:
            cand = math.exp(rng.uniform(math.log(max(lo_bound, 1.0)), math.log(hi_bound * 0.95)))
        else:
            cand = rng.uniform(lo_bound + 0.08 * span, hi_bound * 0.95)
        if all(abs(cand - existing) >= max(min_sep * 0.65, 0.02 * max(cand, existing, 1.0)) for existing in vals):
            vals.append(cand)
    while len(vals) < n:
        cand = lo_bound + (len(vals) + 1) * (span / (n + 2))
        if any(abs(cand - existing) < 1e-3 for existing in vals):
            cand += 0.013 * span
        vals.append(cand)

    rng.shuffle(vals)
    decimals = 2 if span < 15 else 1
    return [round(float(v), decimals) for v in vals]


def _pick_domain(
    chart_type: str,
    series_list: list[Series],
    axis_mode: str,
) -> tuple[float, float]:
    all_vals = [v for s in series_list for v in s.values]
    vmin = min(all_vals)
    vmax = max(all_vals)
    if chart_type == "sbar":
        totals = [sum(s.values[i] for s in series_list) for i in range(len(series_list[0].values))]
        vmax = max(totals)
        return (0.0, round(vmax * 1.15, 2))
    if axis_mode == "log":
        lo = max(0.5, round(vmin * 0.6, 2))
        hi = round(vmax * 1.35, 2)
        return (lo, hi)
    if axis_mode == "truncated":
        lo = round(max(0.0, vmin * rng_truncate_factor(vmin, vmax)), 2)
        hi = round(vmax * 1.12, 2)
        if hi <= lo:
            hi = lo + 10.0
        return (lo, hi)
    return (0.0, round(vmax * 1.15, 2))


def rng_truncate_factor(vmin: float, vmax: float) -> float:
    if vmin <= 0:
        return 0.0
    if vmax - vmin < 0.25 * vmax:
        return 0.85
    return 0.72


def sample_specs(
    count: int,
    split_seed: int,
    chart_types: list[str] | tuple[str, ...] = ("bar", "hbar", "gbar", "line", "scatter", "sbar", "mline"),
    contexts: list[ContextDomain] | None = None,
) -> tuple[list[ChartSpec], dict[str, Counter[str]]]:
    ctx_list = contexts or load_contexts()
    specs: list[ChartSpec] = []
    seen_hashes: set[str] = set()
    coverage: dict[str, Counter[str]] = {
        "chart_type": Counter(),
        "n_items_band": Counter(),
        "min_gap": Counter(),
        "axis": Counter(),
        "gridlines": Counter(),
        "data_labels": Counter(),
        "label_rotation": Counter(),
        "legend_similarity": Counter(),
        "distractors": Counter(),
        "raster_tier": Counter(),
    }

    idx = 0
    attempts = 0
    max_attempts = count * 10 + 50
    while len(specs) < count and attempts < max_attempts:
        attempts += 1
        item_seed = split_seed * 10007 + idx
        rng = random.Random(item_seed)

        chart_type = chart_types[idx % len(chart_types)]
        ctx = ctx_list[(idx // len(chart_types) + (idx % 3)) % len(ctx_list)]

        # Balanced strata via mutually prime strides across idx
        band_idx = (idx + idx // 7) % len(N_ITEMS_BANDS)
        gap_idx = (idx * 3 + idx // 5) % len(GAP_LEVELS)
        axis_idx = (idx * 2 + idx // 3) % len(AXIS_MODES)
        gridlines = bool((idx + idx // 2) % 2 == 0)
        data_labels = bool((idx + idx // 4) % 2 == 1)
        rot_idx = (idx * 5 + idx // 7) % len(ROTATIONS)
        leg_idx = (idx * 2 + idx // 11) % len(LEGEND_MODES)
        dist_idx = (idx + idx // 9) % len(DISTRACTOR_LEVELS)
        raster_idx = (idx * 7 + idx // 3) % len(RASTER_TIERS)

        axis_mode = AXIS_MODES[axis_idx]
        if chart_type in ("sbar", "hbar") and axis_mode == "log":
            axis_mode = "linear_zero"
        if chart_type == "sbar" and axis_mode == "truncated":
            axis_mode = "linear_zero"

        lo_n, hi_n = N_ITEMS_BANDS[band_idx]
        if chart_type in ("gbar", "sbar", "mline"):
            hi_n = min(hi_n, 10)
            lo_n = min(lo_n, hi_n)
        if chart_type == "hbar":
            hi_n = min(hi_n, 12)
            lo_n = min(lo_n, hi_n)
        n_items = rng.randint(lo_n, min(hi_n, len(ctx.categories)))

        categories = rng.sample(list(ctx.categories), k=n_items)
        min_gap = GAP_LEVELS[gap_idx]

        multi_series = chart_type in ("gbar", "sbar", "mline")
        n_series = rng.choice([2, 3]) if multi_series else 1
        legend_mode = LEGEND_MODES[leg_idx] if multi_series else "none"
        palette = PALETTES[legend_mode if multi_series else "distinct"][: max(n_series, 1)]

        val_lo, val_hi = ctx.value_range
        if axis_mode == "truncated":
            # Keep values elevated away from zero so truncation is visually meaningful
            val_lo = max(val_lo, val_hi * 0.42)

        series_list: list[Series] = []
        for s_i in range(n_series):
            vals = _construct_values(
                rng,
                n_items,
                val_lo,
                val_hi,
                min_gap=min_gap,
                is_log=(axis_mode == "log"),
            )
            x_vals: list[float] | None = None
            if chart_type == "scatter":
                x_vals = _construct_values(
                    rng,
                    n_items,
                    10.0,
                    100.0,
                    min_gap=0.05,
                    is_log=False,
                )
            series_list.append(
                Series(
                    name=SERIES_NAMES[s_i] if multi_series else ctx.y_title,
                    values=vals,
                    x_values=x_vals,
                )
            )

        y_domain = _pick_domain(chart_type, series_list, axis_mode)
        x_domain: tuple[float, float] | None = None
        if chart_type == "scatter":
            all_x = [xv for s in series_list if s.x_values for xv in s.x_values]
            x_domain = (0.0, round(max(all_x) * 1.15, 2))

        distractors = DISTRACTOR_LEVELS[dist_idx]
        ref_line: float | None = None
        extra_refs: list[float] = []
        if distractors >= 1 or idx % 3 == 0:
            # Place reference line away from all data values by >= 3% of axis range
            span = y_domain[1] - y_domain[0]
            all_vals = [v for s in series_list for v in s.values]
            candidates = [y_domain[0] + span * frac for frac in (0.35, 0.5, 0.65, 0.42, 0.58, 0.72)]
            for cand in candidates:
                if all(abs(cand - v) >= 0.035 * span for v in all_vals):
                    ref_line = round(cand, 2)
                    break
            if distractors == 3 and ref_line is not None:
                for frac in (0.25, 0.80):
                    c2 = round(y_domain[0] + span * frac, 2)
                    if abs(c2 - ref_line) > 0.08 * span:
                        extra_refs.append(c2)

        rotation = ROTATIONS[rot_idx]
        if chart_type in ("hbar", "scatter"):
            rotation = 0

        # Near-duplicate rejection using rounded values + chart type + sorted categories
        rounded_vec = tuple(round(v, 1) for s in series_list for v in s.values)
        dup_key = hashlib.sha1(
            f"{chart_type}:{sorted(categories)}:{rounded_vec}".encode()
        ).hexdigest()
        idx += 1
        if dup_key in seen_hashes:
            continue
        seen_hashes.add(dup_key)

        width = 680 if n_items <= 10 else 780
        height = 400 if chart_type != "hbar" else max(380, 70 + n_items * 28)

        diff_score = compute_composite_difficulty(
            n_items_band_idx=band_idx,
            gap_idx=gap_idx,
            axis_mode=axis_mode,
            data_labels=data_labels,
            rotation_idx=ROTATIONS.index(rotation),
            legend_mode=legend_mode,
            distractors_idx=dist_idx,
            raster_idx=raster_idx,
        )

        spec_id = hashlib.sha1(f"charttruth:v2:{split_seed}:{len(specs)}:{item_seed}".encode()).hexdigest()[:16]

        spec = ChartSpec(
            spec_id=spec_id,
            chart_type=chart_type,  # type: ignore[arg-type]
            context_id=ctx.id,
            title=ctx.title,
            categories=categories,
            series=series_list,
            x_axis=AxisSpec(
                title=ctx.x_title,
                scale="linear",
                truncated=False,
                domain=x_domain,
                number_format=",.0f",
            ),
            y_axis=AxisSpec(
                title=ctx.y_title,
                scale="log" if axis_mode == "log" else "linear",
                truncated=(axis_mode == "truncated"),
                domain=y_domain,
                number_format=ctx.number_format,
            ),
            gridlines=gridlines,
            data_labels=data_labels,
            label_rotation=rotation,  # type: ignore[arg-type]
            reference_line=ref_line,
            extra_reference_lines=extra_refs,
            palette=palette,
            font="DejaVu Sans",
            size=(width, height),
            seed=item_seed,
            unit=ctx.unit,
            difficulty=DifficultyMeta(
                score=diff_score,
                n_items=n_items,
                min_gap_level=min_gap,
                axis=axis_mode,  # type: ignore[arg-type]
                gridlines=gridlines,
                data_labels=data_labels,
                label_rotation=rotation,  # type: ignore[arg-type]
                legend_similarity=legend_mode,  # type: ignore[arg-type]
                distractors=distractors,
                raster_tier=RASTER_TIERS[raster_idx],  # type: ignore[arg-type]
            ),
        )
        specs.append(spec)

        coverage["chart_type"][chart_type] += 1
        coverage["n_items_band"][f"{lo_n}-{hi_n}"] += 1
        coverage["min_gap"][str(min_gap)] += 1
        coverage["axis"][axis_mode] += 1
        coverage["gridlines"][str(gridlines)] += 1
        coverage["data_labels"][str(data_labels)] += 1
        coverage["label_rotation"][str(rotation)] += 1
        coverage["legend_similarity"][legend_mode] += 1
        coverage["distractors"][str(distractors)] += 1
        coverage["raster_tier"][RASTER_TIERS[raster_idx]] += 1

    return specs, coverage


def format_coverage_table(coverage: dict[str, Counter[str]]) -> dict[str, dict[str, int]]:
    return {k: dict(sorted(v.items())) for k, v in coverage.items()}


def is_near_duplicate(spec: ChartSpec, existing_keys: set[str]) -> tuple[bool, str]:
    vec = tuple(round(v, 1) for s in spec.series for v in s.values)
    key = hashlib.sha1(f"{spec.chart_type}:{sorted(spec.categories)}:{vec}".encode()).hexdigest()
    return (key in existing_keys, key)


def filter_coverage_summary(coverage: dict[str, Counter[str]]) -> dict[str, Any]:
    return format_coverage_table(coverage)
