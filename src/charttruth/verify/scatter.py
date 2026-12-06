from __future__ import annotations

import math

from lxml import etree

from ..spec import ChartSpec
from .axis_fit import CalibratedAxis, DiscreteAxis
from .svg_parse import cumulative_offset


def measure_scatter(
    root: etree._Element,
    spec: ChartSpec,
    x_axis: CalibratedAxis | DiscreteAxis | None,
    y_axis: CalibratedAxis | DiscreteAxis | None,
) -> tuple[dict[str, dict[str, float]], dict[str, float], str]:
    if not isinstance(x_axis, CalibratedAxis) or not isinstance(y_axis, CalibratedAxis):
        return {}, {}, "axis_type_mismatch_for_scatter"
    if x_axis.r2 < 0.999:
        return {}, {}, f"x_axis_r2_low:{x_axis.r2:.5f}"
    if y_axis.r2 < 0.999:
        return {}, {}, f"y_axis_r2_low:{y_axis.r2:.5f}"

    symbol_els = root.xpath(
        './/*[contains(@class, "mark-symbol") and not(contains(@class, "role-legend-symbol"))]//*[local-name()="path"]'
    )
    if not symbol_els:
        return {}, {}, "no_scatter_symbols_found"

    # Point category labels sit inside mark-text role-mark (excluding role-axis / role-legend / title)
    label_els = root.xpath(
        './/*[contains(@class, "mark-text") and contains(@class, "role-mark")]//*[local-name()="text"]'
    )
    if len(label_els) != len(symbol_els):
        return {}, {}, f"scatter_label_symbol_count_mismatch:{len(label_els)}!={len(symbol_els)}"

    pts: list[tuple[float, float]] = [cumulative_offset(sym) for sym in symbol_els]
    lbls: list[tuple[str, float, float]] = []
    for txt in label_els:
        lx, ly = cumulative_offset(txt)
        lbls.append(((txt.text or "").strip(), lx, ly))

    s_name = spec.series[0].name
    y_measured: dict[str, dict[str, float]] = {s_name: {}}
    x_measured: dict[str, float] = {}
    used_pts: set[int] = set()

    for cat_text, lx, ly in lbls:
        best_idx = min(range(len(pts)), key=lambda i: math.hypot(pts[i][0] - lx, pts[i][1] - ly))
        if best_idx in used_pts:
            return {}, {}, f"duplicate_point_label_mapping:{cat_text}"
        used_pts.add(best_idx)
        px, py = pts[best_idx]
        if cat_text in y_measured[s_name]:
            return {}, {}, f"duplicate_category_mapping:{cat_text}"
        y_measured[s_name][cat_text] = y_axis.to_value(py)
        x_measured[cat_text] = x_axis.to_value(px)

    return y_measured, x_measured, ""
