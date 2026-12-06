from __future__ import annotations

from lxml import etree

from ..spec import ChartSpec
from .axis_fit import CalibratedAxis, DiscreteAxis
from .bar import extract_legend_color_map
from .svg_parse import cumulative_offset, parse_line_path


def measure_lines(
    root: etree._Element,
    spec: ChartSpec,
    x_axis: CalibratedAxis | DiscreteAxis | None,
    y_axis: CalibratedAxis | DiscreteAxis | None,
) -> tuple[dict[str, dict[str, float]], str]:
    if not isinstance(y_axis, CalibratedAxis) or not isinstance(x_axis, DiscreteAxis):
        return {}, "axis_type_mismatch_for_line"
    if y_axis.r2 < 0.999:
        return {}, f"axis_r2_low:{y_axis.r2:.5f}"

    line_paths = root.xpath('.//*[contains(@class, "mark-line")]//*[local-name()="path"]')
    if len(line_paths) != len(spec.series):
        return {}, f"line_series_count_mismatch:{len(line_paths)}!={len(spec.series)}"
    for lp in line_paths:
        pts = parse_line_path(lp.get("d") or "")
        if len(pts) != len(spec.categories):
            return {}, f"line_vertex_count_mismatch:{len(pts)}!={len(spec.categories)}"

    symbol_els = root.xpath(
        './/*[contains(@class, "mark-symbol") and not(contains(@class, "role-legend-symbol"))]//*[local-name()="path"]'
    )
    if not symbol_els:
        return {}, "no_line_point_symbols_found"

    legend_map = extract_legend_color_map(root)
    single_series_name = spec.series[0].name
    measured: dict[str, dict[str, float]] = {}

    for sym in symbol_els:
        cx, cy = cumulative_offset(sym)
        nearest_cat, _ = min(x_axis.labels, key=lambda item: abs(item[1] - cx))
        if spec.chart_type == "line":
            s_name = single_series_name
        else:
            fill = (sym.get("fill") or "").strip().lower()
            s_name = legend_map.get(fill, "")
            if not s_name:
                return {}, f"legend_color_unmapped:{fill}"
        measured.setdefault(s_name, {})
        if nearest_cat in measured[s_name]:
            return {}, f"duplicate_category_mapping:{s_name}:{nearest_cat}"
        measured[s_name][nearest_cat] = y_axis.to_value(cy)

    return measured, ""
