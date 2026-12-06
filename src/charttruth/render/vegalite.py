from __future__ import annotations

import re
from typing import Any

import vl_convert as vlc

from ..spec import ChartSpec

_CLIP_DEF_RE = re.compile(r'\bid="(clip\d+)"')
_CLIP_REF_RE = re.compile(r'url\(#(clip\d+)\)')


def normalize_svg_ids(svg: str) -> str:
    """Normalize process-global Vega clip-path IDs so identical specs yield byte-identical SVGs."""
    seen: dict[str, str] = {}
    for match in _CLIP_DEF_RE.finditer(svg):
        old_id = match.group(1)
        if old_id not in seen:
            seen[old_id] = f"clip_norm_{len(seen) + 1}"
    if not seen:
        return svg

    def _sub_def(m: re.Match[str]) -> str:
        old_id = m.group(1)
        return f'id="{seen.get(old_id, old_id)}"'

    def _sub_ref(m: re.Match[str]) -> str:
        old_id = m.group(1)
        return f"url(#{seen.get(old_id, old_id)})"

    out = _CLIP_DEF_RE.sub(_sub_def, svg)
    out = _CLIP_REF_RE.sub(_sub_ref, out)
    return out


def spec_to_vegalite(spec: ChartSpec) -> dict[str, Any]:
    w, h = spec.size
    rows: list[dict[str, Any]] = []
    if spec.chart_type == "scatter":
        for s in spec.series:
            assert s.x_values is not None
            for cat, xv, yv in zip(spec.categories, s.x_values, s.values):
                rows.append({"category": cat, "series": s.name, "x": xv, "value": yv})
    else:
        for s in spec.series:
            for cat, yv in zip(spec.categories, s.values):
                rows.append({"category": cat, "series": s.name, "value": yv})

    y_scale: dict[str, Any] = {"type": spec.y_axis.scale}
    if spec.y_axis.domain is not None:
        y_scale["domain"] = list(spec.y_axis.domain)
    if spec.y_axis.scale == "linear" and not spec.y_axis.truncated:
        y_scale["zero"] = True
    else:
        y_scale["zero"] = False

    val_axis: dict[str, Any] = {
        "title": spec.y_axis.title,
        "grid": spec.gridlines,
        "tickCount": 6,
        "format": spec.y_axis.number_format,
    }
    cat_axis: dict[str, Any] = {
        "title": spec.x_axis.title,
        "labelAngle": -spec.label_rotation if spec.chart_type != "hbar" else 0,
        "grid": False,
        "labelOverlap": False,
    }

    layers: list[dict[str, Any]] = []
    palette = spec.palette
    series_names = [s.name for s in spec.series]

    if spec.chart_type == "bar":
        layers.append({
            "mark": {"type": "bar", "color": palette[0], "clip": True},
            "encoding": {
                "x": {"field": "category", "type": "nominal", "sort": spec.categories, "axis": cat_axis},
                "y": {"field": "value", "type": "quantitative", "scale": y_scale, "axis": val_axis},
            },
        })
        if spec.data_labels:
            layers.append({
                "mark": {"type": "text", "dy": -6, "fontSize": 10, "color": "#111827"},
                "encoding": {
                    "x": {"field": "category", "type": "nominal", "sort": spec.categories},
                    "y": {"field": "value", "type": "quantitative", "scale": y_scale},
                    "text": {"field": "value", "type": "quantitative", "format": spec.y_axis.number_format},
                },
            })

    elif spec.chart_type == "hbar":
        layers.append({
            "mark": {"type": "bar", "color": palette[0], "clip": True},
            "encoding": {
                "y": {"field": "category", "type": "nominal", "sort": spec.categories, "axis": {**cat_axis, "labelAngle": 0}},
                "x": {"field": "value", "type": "quantitative", "scale": y_scale, "axis": val_axis},
            },
        })
        if spec.data_labels:
            layers.append({
                "mark": {"type": "text", "dx": 4, "align": "left", "fontSize": 10, "color": "#111827"},
                "encoding": {
                    "y": {"field": "category", "type": "nominal", "sort": spec.categories},
                    "x": {"field": "value", "type": "quantitative", "scale": y_scale},
                    "text": {"field": "value", "type": "quantitative", "format": spec.y_axis.number_format},
                },
            })

    elif spec.chart_type == "gbar":
        layers.append({
            "mark": {"type": "bar", "clip": True},
            "encoding": {
                "x": {"field": "category", "type": "nominal", "sort": spec.categories, "axis": cat_axis},
                "xOffset": {"field": "series", "sort": series_names},
                "y": {"field": "value", "type": "quantitative", "scale": y_scale, "axis": val_axis},
                "color": {
                    "field": "series",
                    "type": "nominal",
                    "sort": series_names,
                    "scale": {"domain": series_names, "range": palette[: len(series_names)]},
                    "legend": {"title": "Series", "orient": "top"},
                },
            },
        })
        if spec.data_labels:
            layers.append({
                "mark": {"type": "text", "dy": -5, "fontSize": 9, "color": "#111827"},
                "encoding": {
                    "x": {"field": "category", "type": "nominal", "sort": spec.categories},
                    "xOffset": {"field": "series", "sort": series_names},
                    "y": {"field": "value", "type": "quantitative", "scale": y_scale},
                    "text": {"field": "value", "type": "quantitative", "format": spec.y_axis.number_format},
                },
            })

    elif spec.chart_type == "sbar":
        layers.append({
            "mark": {"type": "bar", "clip": True},
            "encoding": {
                "x": {"field": "category", "type": "nominal", "sort": spec.categories, "axis": cat_axis},
                "y": {"field": "value", "type": "quantitative", "stack": "zero", "scale": y_scale, "axis": val_axis},
                "color": {
                    "field": "series",
                    "type": "nominal",
                    "sort": series_names,
                    "scale": {"domain": series_names, "range": palette[: len(series_names)]},
                    "legend": {"title": "Series", "orient": "top"},
                },
                "order": {"field": "series", "type": "nominal", "sort": series_names},
            },
        })

    elif spec.chart_type == "line":
        layers.append({
            "mark": {"type": "line", "point": {"size": 70, "filled": True}, "color": palette[0], "strokeWidth": 2.5},
            "encoding": {
                "x": {"field": "category", "type": "nominal", "sort": spec.categories, "axis": cat_axis},
                "y": {"field": "value", "type": "quantitative", "scale": y_scale, "axis": val_axis},
            },
        })
        if spec.data_labels:
            layers.append({
                "mark": {"type": "text", "dy": -9, "fontSize": 10, "color": "#111827"},
                "encoding": {
                    "x": {"field": "category", "type": "nominal", "sort": spec.categories},
                    "y": {"field": "value", "type": "quantitative", "scale": y_scale},
                    "text": {"field": "value", "type": "quantitative", "format": spec.y_axis.number_format},
                },
            })

    elif spec.chart_type == "mline":
        layers.append({
            "mark": {"type": "line", "point": {"size": 65, "filled": True}, "strokeWidth": 2.5},
            "encoding": {
                "x": {"field": "category", "type": "nominal", "sort": spec.categories, "axis": cat_axis},
                "y": {"field": "value", "type": "quantitative", "scale": y_scale, "axis": val_axis},
                "color": {
                    "field": "series",
                    "type": "nominal",
                    "sort": series_names,
                    "scale": {"domain": series_names, "range": palette[: len(series_names)]},
                    "legend": {"title": "Series", "orient": "top"},
                },
            },
        })

    elif spec.chart_type == "scatter":
        x_scale: dict[str, Any] = {"type": spec.x_axis.scale, "zero": True}
        if spec.x_axis.domain is not None:
            x_scale["domain"] = list(spec.x_axis.domain)
        x_quant_axis: dict[str, Any] = {
            "title": spec.x_axis.title,
            "grid": spec.gridlines,
            "tickCount": 6,
            "format": spec.x_axis.number_format,
        }
        layers.append({
            "mark": {"type": "point", "filled": True, "size": 95, "color": palette[0]},
            "encoding": {
                "x": {"field": "x", "type": "quantitative", "scale": x_scale, "axis": x_quant_axis},
                "y": {"field": "value", "type": "quantitative", "scale": y_scale, "axis": val_axis},
            },
        })
        if spec.data_labels or len(spec.categories) <= 12:
            layers.append({
                "mark": {"type": "text", "dx": 7, "dy": -7, "align": "left", "fontSize": 10, "color": "#111827"},
                "encoding": {
                    "x": {"field": "x", "type": "quantitative", "scale": x_scale},
                    "y": {"field": "value", "type": "quantitative", "scale": y_scale},
                    "text": {"field": "category", "type": "nominal"},
                },
            })

    if spec.reference_line is not None and spec.chart_type != "sbar":
        ref_enc = (
            {"x": {"datum": spec.reference_line}}
            if spec.chart_type == "hbar"
            else {"y": {"datum": spec.reference_line}}
        )
        layers.append({
            "mark": {"type": "rule", "color": "#ef4444", "strokeDash": [6, 4], "strokeWidth": 2},
            "encoding": ref_enc,
        })

    for extra_val in spec.extra_reference_lines:
        if spec.chart_type == "sbar":
            continue
        extra_enc = {"x": {"datum": extra_val}} if spec.chart_type == "hbar" else {"y": {"datum": extra_val}}
        layers.append({
            "mark": {"type": "rule", "color": "#9ca3af", "strokeDash": [3, 3], "strokeWidth": 1.2},
            "encoding": extra_enc,
        })

    vl: dict[str, Any] = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "width": max(w - 150, 320),
        "height": max(h - 140, 200),
        "padding": {"left": 16, "right": 24, "top": 14, "bottom": 16},
        "background": "#ffffff",
        "title": {"text": spec.title, "fontSize": 15, "font": spec.font, "anchor": "middle"},
        "data": {"values": rows},
        "layer": layers,
        "config": {
            "font": spec.font,
            "axis": {
                "labelFont": spec.font,
                "titleFont": spec.font,
                "labelFontSize": 11,
                "titleFontSize": 12,
                "labelColor": "#111827",
                "titleColor": "#111827",
                "domainColor": "#111827",
                "tickColor": "#111827",
            },
            "legend": {
                "labelFont": spec.font,
                "titleFont": spec.font,
                "labelFontSize": 11,
                "titleFontSize": 11,
            },
            "view": {"stroke": "#e5e7eb"},
        },
    }
    return vl


def render_svg(spec: ChartSpec) -> str:
    vl_spec = spec_to_vegalite(spec)
    svg = vlc.vegalite_to_svg(vl_spec)
    return normalize_svg_ids(svg)
