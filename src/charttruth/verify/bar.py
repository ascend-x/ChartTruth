from __future__ import annotations

from lxml import etree

from ..spec import ChartSpec
from .axis_fit import CalibratedAxis, DiscreteAxis
from .svg_parse import cumulative_offset, parse_rect_path


def extract_legend_color_map(root: etree._Element) -> dict[str, str]:
    """Map SVG fill color hex -> series name from legend entries."""
    mapping: dict[str, str] = {}
    scopes = root.xpath('.//*[contains(@class, "role-legend-entry")]//*[contains(@class, "role-scope")]')
    if scopes:
        for scope in scopes:
            for item_g in scope:
                syms = item_g.xpath('.//*[contains(@class, "role-legend-symbol")]//*[@fill]')
                lbls = item_g.xpath('.//*[contains(@class, "role-legend-label")]//*[local-name()="text"]')
                if syms and lbls:
                    color = (syms[0].get("fill") or "").strip().lower()
                    name = (lbls[0].text or "").strip()
                    if color and name:
                        mapping[color] = name
    if not mapping:
        syms = root.xpath('.//*[contains(@class, "role-legend-symbol")]//*[@fill]')
        lbls = root.xpath('.//*[contains(@class, "role-legend-label")]//*[local-name()="text"]')
        for sym, lbl in zip(syms, lbls):
            color = (sym.get("fill") or "").strip().lower()
            name = (lbl.text or "").strip()
            if color and name:
                mapping[color] = name
    return mapping


def measure_bars(
    root: etree._Element,
    spec: ChartSpec,
    x_axis: CalibratedAxis | DiscreteAxis | None,
    y_axis: CalibratedAxis | DiscreteAxis | None,
) -> tuple[dict[str, dict[str, float]], str]:
    rects = root.xpath('.//*[contains(@class, "mark-rect")]//*[local-name()="path"]')
    if not rects:
        return {}, "no_bar_marks_found"

    legend_map = extract_legend_color_map(root)
    single_series_name = spec.series[0].name

    if spec.chart_type == "hbar":
        if not isinstance(x_axis, CalibratedAxis) or not isinstance(y_axis, DiscreteAxis):
            return {}, "axis_type_mismatch_for_hbar"
        if x_axis.r2 < 0.999:
            return {}, f"axis_r2_low:{x_axis.r2:.5f}"
        measured: dict[str, dict[str, float]] = {single_series_name: {}}
        for path_el in rects:
            parsed = parse_rect_path(path_el.get("d") or "")
            if parsed is None:
                return {}, "unparseable_rect_path"
            lx, ly, w, h = parsed
            ox, oy = cumulative_offset(path_el)
            right_edge = ox + lx + w
            center_y = oy + ly + h / 2.0
            nearest_cat, _ = min(y_axis.labels, key=lambda item: abs(item[1] - center_y))
            if nearest_cat in measured[single_series_name]:
                return {}, f"duplicate_category_mapping:{nearest_cat}"
            measured[single_series_name][nearest_cat] = x_axis.to_value(right_edge)
        return measured, ""

    # Vertical bar, gbar, or sbar
    if not isinstance(y_axis, CalibratedAxis) or not isinstance(x_axis, DiscreteAxis):
        return {}, "axis_type_mismatch_for_vertical_bar"
    if y_axis.r2 < 0.999:
        return {}, f"axis_r2_low:{y_axis.r2:.5f}"

    measured_multi: dict[str, dict[str, float]] = {}
    for path_el in rects:
        parsed = parse_rect_path(path_el.get("d") or "")
        if parsed is None:
            return {}, "unparseable_rect_path"
        lx, ly, w, h = parsed
        ox, oy = cumulative_offset(path_el)
        top_edge = oy + ly
        bottom_edge = top_edge + h
        center_x = ox + lx + w / 2.0
        nearest_cat, _ = min(x_axis.labels, key=lambda item: abs(item[1] - center_x))

        if spec.chart_type == "bar":
            s_name = single_series_name
        else:
            fill = (path_el.get("fill") or "").strip().lower()
            s_name = legend_map.get(fill, "")
            if not s_name:
                return {}, f"legend_color_unmapped:{fill}"

        if s_name not in measured_multi:
            measured_multi[s_name] = {}
        if nearest_cat in measured_multi[s_name]:
            return {}, f"duplicate_category_mapping:{s_name}:{nearest_cat}"

        if spec.chart_type == "sbar":
            val = y_axis.to_value(top_edge) - y_axis.to_value(bottom_edge)
        else:
            val = y_axis.to_value(top_edge)
        measured_multi[s_name][nearest_cat] = val

    return measured_multi, ""
