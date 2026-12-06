from __future__ import annotations

from dataclasses import dataclass

from ..questions.base import MeasuredData
from ..spec import ChartSpec, VerifierReport
from .axis_fit import CalibratedAxis, extract_axes
from .bar import measure_bars
from .line import measure_lines
from .scatter import measure_scatter
from .svg_parse import strip_semantics


@dataclass(frozen=True)
class VerificationOutcome:
    report: VerifierReport
    measured: MeasuredData


def verify_svg(
    svg: str,
    spec: ChartSpec,
    max_err_threshold: float = 0.005,
    min_r2: float = 0.999,
) -> VerificationOutcome:
    try:
        root = strip_semantics(svg)
    except Exception as exc:
        return VerificationOutcome(
            report=VerifierReport(ok=False, reason=f"svg_parse_error:{exc}", max_err_frac=1.0, r2=0.0),
            measured={},
        )

    x_scale = spec.x_axis.scale
    y_scale = spec.y_axis.scale
    if spec.chart_type == "hbar":
        # For horizontal bar, value axis is x and discrete axis is y
        x_axis, y_axis = extract_axes(root, x_scale=y_scale, y_scale="linear")
        val_axis = x_axis if isinstance(x_axis, CalibratedAxis) else None
        x_cal_r2 = 1.0
    else:
        x_axis, y_axis = extract_axes(root, x_scale=x_scale, y_scale=y_scale)
        val_axis = y_axis if isinstance(y_axis, CalibratedAxis) else None
        x_cal_r2 = x_axis.r2 if isinstance(x_axis, CalibratedAxis) else 1.0

    if val_axis is None:
        return VerificationOutcome(
            report=VerifierReport(ok=False, reason="value_axis_not_calibrated", max_err_frac=1.0, r2=0.0),
            measured={},
        )
    if val_axis.r2 < min_r2:
        return VerificationOutcome(
            report=VerifierReport(
                ok=False,
                reason=f"axis_r2_below_threshold:{val_axis.r2:.6f}",
                max_err_frac=1.0,
                r2=round(val_axis.r2, 6),
                x_r2=round(x_cal_r2, 6),
            ),
            measured={},
        )

    x_measured: dict[str, float] = {}
    if spec.chart_type in ("bar", "hbar", "gbar", "sbar"):
        measured, reason = measure_bars(root, spec, x_axis, y_axis)
    elif spec.chart_type in ("line", "mline"):
        measured, reason = measure_lines(root, spec, x_axis, y_axis)
    elif spec.chart_type == "scatter":
        measured, x_measured, reason = measure_scatter(root, spec, x_axis, y_axis)
    else:
        return VerificationOutcome(
            report=VerifierReport(ok=False, reason=f"unsupported_chart_type:{spec.chart_type}", max_err_frac=1.0, r2=0.0),
            measured={},
        )

    if reason:
        return VerificationOutcome(
            report=VerifierReport(
                ok=False,
                reason=reason,
                max_err_frac=1.0,
                r2=round(val_axis.r2, 6),
                x_r2=round(x_cal_r2, 6),
            ),
            measured={},
        )

    expected_series = {s.name for s in spec.series}
    if set(measured.keys()) != expected_series:
        return VerificationOutcome(
            report=VerifierReport(
                ok=False,
                reason="series_set_mismatch",
                max_err_frac=1.0,
                r2=round(val_axis.r2, 6),
                x_r2=round(x_cal_r2, 6),
            ),
            measured=measured,
        )

    expected_cats = set(spec.categories)
    for s_name, cat_map in measured.items():
        if set(cat_map.keys()) != expected_cats:
            return VerificationOutcome(
                report=VerifierReport(
                    ok=False,
                    reason=f"category_set_mismatch:{s_name}",
                    max_err_frac=1.0,
                    r2=round(val_axis.r2, 6),
                    x_r2=round(x_cal_r2, 6),
                ),
                measured=measured,
            )

    all_spec_vals = [v for s in spec.series for v in s.values]
    if val_axis.scale == "log":
        import math

        axis_range = max(val_axis.tick_span, 1.0)
        errors = []
        for s in spec.series:
            cat_map = measured[s.name]
            for cat, spec_val in zip(spec.categories, s.values):
                m_val = cat_map[cat]
                err = abs(math.log10(max(m_val, 1e-9)) - math.log10(max(spec_val, 1e-9))) / axis_range
                errors.append(err)
    else:
        axis_range = max(val_axis.tick_span, (max(all_spec_vals) - min(all_spec_vals)) if all_spec_vals else 1.0, 1e-6)
        errors = []
        for s in spec.series:
            cat_map = measured[s.name]
            for cat, spec_val in zip(spec.categories, s.values):
                m_val = cat_map[cat]
                err = abs(m_val - spec_val) / axis_range
                errors.append(err)

    if spec.chart_type == "scatter" and isinstance(x_axis, CalibratedAxis):
        x_spec = spec.series[0].x_values or []
        x_range = max(x_axis.tick_span, (max(x_spec) - min(x_spec)) if x_spec else 1.0, 1e-6)
        for cat, xv in zip(spec.categories, x_spec):
            errors.append(abs(x_measured[cat] - xv) / x_range)

    max_err = max(errors, default=0.0)
    ok = (val_axis.r2 >= min_r2) and (x_cal_r2 >= min_r2) and (max_err <= max_err_threshold)
    return VerificationOutcome(
        report=VerifierReport(
            ok=ok,
            reason="" if ok else f"geometry_value_mismatch:{max_err:.5f}",
            max_err_frac=round(max_err, 6),
            r2=round(val_axis.r2, 6),
            x_r2=round(x_cal_r2, 6),
            tick_step=val_axis.tick_step,
        ),
        measured=measured,
    )
