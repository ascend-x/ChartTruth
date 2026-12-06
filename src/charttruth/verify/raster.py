from __future__ import annotations

import cv2
import numpy as np
from lxml import etree

from ..spec import ChartSpec
from .svg_parse import cumulative_offset, parse_rect_path


def _hex_to_bgr(hex_color: str) -> np.ndarray:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return np.array([b, g, r], dtype=np.int16)


def _extract_plot_clip_box(root: etree._Element) -> tuple[float, float, float, float] | None:
    bgs = root.xpath('.//*[contains(@class, "role-frame")]//*[contains(@class, "background")]')
    if not bgs:
        return None
    bg = bgs[0]
    parsed = parse_rect_path(bg.get("d") or "")
    if parsed is None:
        return None
    lx, ly, w, h = parsed
    ox, oy = cumulative_offset(bg)
    return (ox + lx, oy + ly, ox + lx + w, oy + ly + h)


def check_raster_consistency(
    png_path_str: str,
    svg: str,
    spec: ChartSpec,
    scale: float = 2.0,
    max_err_px: float = 1.5,
) -> tuple[bool, float]:
    """Segment colored bar marks in the clean PNG and compare pixel bboxes to clipped SVG extents."""
    if spec.chart_type not in ("bar", "hbar", "gbar"):
        return (True, 0.0)
    if spec.difficulty and spec.difficulty.legend_similarity in ("similar", "near_gray"):
        return (True, 0.0)

    img = cv2.imread(png_path_str)
    if img is None:
        return (False, 999.0)

    root = etree.fromstring(svg.encode("utf-8"))
    clip_box = _extract_plot_clip_box(root)
    rects = root.xpath('.//*[contains(@class, "mark-rect")]//*[local-name()="path"]')
    if not rects:
        return (False, 999.0)

    svg_boxes: list[tuple[float, float, float, float, str]] = []
    for path_el in rects:
        parsed = parse_rect_path(path_el.get("d") or "")
        if parsed is None:
            continue
        lx, ly, w, h = parsed
        ox, oy = cumulative_offset(path_el)
        x0, y0, x1, y1 = ox + lx, oy + ly, ox + lx + w, oy + ly + h
        if clip_box is not None:
            x0 = max(x0, clip_box[0])
            y0 = max(y0, clip_box[1])
            x1 = min(x1, clip_box[2])
            y1 = min(y1, clip_box[3])
        cw_svg = x1 - x0
        ch_svg = y1 - y0
        if cw_svg < 1.0 or ch_svg < 1.0:
            continue
        fill = (path_el.get("fill") or spec.palette[0]).strip().lower()
        svg_boxes.append((x0 * scale, y0 * scale, cw_svg * scale, ch_svg * scale, fill))

    if not svg_boxes:
        return (True, 0.0)

    max_diff = 0.0
    by_color: dict[str, list[tuple[float, float, float, float]]] = {}
    for x, y, w, h, c in svg_boxes:
        by_color.setdefault(c, []).append((x, y, w, h))

    img_i16 = img.astype(np.int16)
    kernel = np.ones((3, 3), np.uint8)
    for color_hex, boxes in by_color.items():
        if not color_hex.startswith("#") or len(color_hex) != 7:
            continue
        target = _hex_to_bgr(color_hex)
        dist = np.linalg.norm(img_i16 - target, axis=2)
        mask = (dist < 28.0).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        n_labels, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        comps: list[tuple[float, float, float, float]] = []
        for lbl in range(1, n_labels):
            cx, cy, cw, ch, area = stats[lbl]
            if area >= 25 and cw >= 4 and ch >= 4:
                comps.append((float(cx), float(cy), float(cw), float(ch)))
        if not comps:
            return (False, 999.0)
        for sx, sy, sw, sh in boxes:
            scx, scy = sx + sw / 2.0, sy + sh / 2.0
            best = min(
                comps,
                key=lambda b: abs((b[0] + b[2] / 2.0) - scx) + abs((b[1] + b[3] / 2.0) - scy),
            )
            diff = max(
                abs(best[0] - sx),
                abs(best[1] - sy),
                abs((best[0] + best[2]) - (sx + sw)),
                abs((best[1] + best[3]) - (sy + sh)),
            )
            max_diff = max(max_diff, diff / scale)

    return (max_diff <= max_err_px, round(max_diff, 3))
