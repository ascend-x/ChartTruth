from __future__ import annotations

import math
import re
from dataclasses import dataclass

from lxml import etree

from .svg_parse import cumulative_offset

_NUM_LABEL_RE = re.compile(r"^[+-−]?\d[\d,]*(?:\.\d+)?\s*[kKmM]?$")


@dataclass(frozen=True)
class CalibratedAxis:
    orientation: str  # "x" or "y"
    scale: str  # "linear" or "log"
    slope: float
    intercept: float
    r2: float
    tick_span: float
    tick_step: float | None

    def to_value(self, pixel: float) -> float:
        raw = self.slope * pixel + self.intercept
        if self.scale == "log":
            return float(10.0**raw)
        return float(raw)


@dataclass(frozen=True)
class DiscreteAxis:
    orientation: str  # "x" or "y"
    labels: list[tuple[str, float]]  # (category_text, pixel_center)


def parse_tick_number(text: str) -> float | None:
    cleaned = (text or "").strip().replace("−", "-")
    if not cleaned or not _NUM_LABEL_RE.match(cleaned):
        return None
    mult = 1.0
    if cleaned[-1] in ("k", "K"):
        mult = 1_000.0
        cleaned = cleaned[:-1]
    elif cleaned[-1] in ("m", "M"):
        mult = 1_000_000.0
        cleaned = cleaned[:-1]
    try:
        return float(cleaned.replace(",", "")) * mult
    except ValueError:
        return None


def _linear_fit(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 1e-12:
        return (0.0, my, 0.0)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    intercept = my - slope * mx
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 1.0
    return (slope, intercept, r2)


def extract_axes(
    root: etree._Element,
    x_scale: str = "linear",
    y_scale: str = "linear",
) -> tuple[CalibratedAxis | DiscreteAxis | None, CalibratedAxis | DiscreteAxis | None]:
    """Locate X and Y axes purely by SVG classes and tick geometry."""
    x_quant: CalibratedAxis | None = None
    y_quant: CalibratedAxis | None = None
    x_disc: DiscreteAxis | None = None
    y_disc: DiscreteAxis | None = None

    axis_groups = root.xpath('.//*[contains(@class, "role-axis") and not(contains(@class, "role-axis-grid"))]')
    # Filter to top-level role-axis groups (have role-axis-tick or role-axis-label inside)
    for g in axis_groups:
        cls = g.get("class") or ""
        if "mark-group" not in cls or "role-axis" not in cls.split():
            continue

        tick_lines = g.xpath('.//*[contains(@class, "role-axis-tick")]//*[local-name()="line"]')
        label_texts = g.xpath('.//*[contains(@class, "role-axis-label")]//*[local-name()="text"]')
        if not tick_lines or not label_texts:
            continue

        # Orientation from tick line direction: horizontal tick (x2 != 0, y2 == 0) => Y axis
        sample_tick = tick_lines[0]
        x2 = float(sample_tick.get("x2") or 0.0)
        y2 = float(sample_tick.get("y2") or 0.0)
        if abs(x2) > abs(y2):
            orientation = "y"
        elif abs(y2) > abs(x2):
            orientation = "x"
        else:
            continue

        tick_coords: list[float] = []
        for ln in tick_lines:
            tx, ty = cumulative_offset(ln)
            tick_coords.append(ty if orientation == "y" else tx)

        raw_labels: list[tuple[str, float]] = []
        for txt_el in label_texts:
            label_str = (txt_el.text or "").strip()
            lx, ly = cumulative_offset(txt_el)
            raw_labels.append((label_str, ly if orientation == "y" else lx))

        # Check if numeric axis
        numeric_pairs: list[tuple[float, float, float | None]] = []
        # Pair each label with tick coordinate by index when lengths match, else nearest tick
        for idx, (label_str, lp) in enumerate(raw_labels):
            num = parse_tick_number(label_str)
            if num is None:
                continue
            tp: float | None = None
            if len(tick_coords) == len(raw_labels):
                tp = tick_coords[idx]
            elif tick_coords:
                nearest = min(tick_coords, key=lambda t: abs(t - lp))
                if abs(nearest - lp) <= 8.0:
                    tp = nearest
            numeric_pairs.append((num, lp, tp))

        scale_type = y_scale if orientation == "y" else x_scale
        non_empty_labels = [(lbl, pos) for lbl, pos in raw_labels if lbl]

        if len(numeric_pairs) >= 2 and len(numeric_pairs) >= max(2, len(non_empty_labels) // 2):
            if scale_type == "log" and any(v <= 0 for v, _, _ in numeric_pairs):
                continue
            targets = [math.log10(v) if scale_type == "log" else v for v, _, _ in numeric_pairs]
            label_pixels = [lp for _, lp, _ in numeric_pairs]
            slope, label_intercept, r2 = _linear_fit(label_pixels, targets)

            # Intercept calibrated from tick lines (integers) while slope comes from precise label positions
            tick_pairs = [(t, tp) for t, (_, _, tp) in zip(targets, numeric_pairs) if tp is not None]
            if tick_pairs:
                intercept = sum(t - slope * tp for t, tp in tick_pairs) / len(tick_pairs)
            else:
                intercept = label_intercept

            vals_linear = [v for v, _, _ in numeric_pairs]
            if scale_type == "log":
                tick_span = max(targets) - min(targets)
                tick_step = None
            else:
                tick_span = max(vals_linear) - min(vals_linear)
                sorted_vals = sorted(set(vals_linear))
                diffs = [b - a for a, b in zip(sorted_vals, sorted_vals[1:]) if b > a]
                tick_step = min(diffs) if diffs else None

            cal = CalibratedAxis(
                orientation=orientation,
                scale=scale_type,
                slope=slope,
                intercept=intercept,
                r2=r2,
                tick_span=tick_span,
                tick_step=tick_step,
            )
            if orientation == "x":
                x_quant = cal
            else:
                y_quant = cal
        else:
            disc = DiscreteAxis(orientation=orientation, labels=non_empty_labels)
            if orientation == "x":
                x_disc = disc
            else:
                y_disc = disc

    return (x_quant or x_disc, y_quant or y_disc)
