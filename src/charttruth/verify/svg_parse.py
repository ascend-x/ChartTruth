from __future__ import annotations

import re

from lxml import etree

_TRANSLATE_RE = re.compile(r"translate\(\s*([+-]?\d+(?:\.\d+)?)(?:[\s,]+([+-]?\d+(?:\.\d+)?))?\s*\)")
_PATH_TOKEN_RE = re.compile(r"[MmHhVvLlZz]|[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def strip_semantics(svg: str) -> etree._Element:
    """Parse SVG and remove all aria-* and role attributes before geometry verification."""
    parser = etree.XMLParser(remove_comments=True)
    root = etree.fromstring(svg.encode("utf-8"), parser=parser)
    for elem in root.iter():
        to_delete = [attr for attr in elem.attrib if attr == "role" or attr.startswith("aria-")]
        for attr in to_delete:
            del elem.attrib[attr]
    return root


def parse_translate(transform: str | None) -> tuple[float, float]:
    if not transform:
        return (0.0, 0.0)
    tx, ty = 0.0, 0.0
    for match in _TRANSLATE_RE.finditer(transform):
        tx += float(match.group(1))
        if match.group(2) is not None:
            ty += float(match.group(2))
    return (tx, ty)


def cumulative_offset(elem: etree._Element) -> tuple[float, float]:
    """Sum translate(x, y) offsets across elem and all its ancestors."""
    x, y = 0.0, 0.0
    cur: etree._Element | None = elem
    while cur is not None:
        dx, dy = parse_translate(cur.get("transform"))
        x += dx
        y += dy
        cur = cur.getparent()
    return (x, y)


def parse_rect_path(d: str) -> tuple[float, float, float, float] | None:
    """Parse a rectangular SVG path (e.g. 'M x,y h w v h h -w Z') into (x, y, width, height)."""
    tokens = _PATH_TOKEN_RE.findall(d or "")
    if not tokens:
        return None
    pts: list[tuple[float, float]] = []
    idx = 0
    cmd = ""
    cx, cy = 0.0, 0.0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok in "MmHhVvLlZz":
            cmd = tok
            idx += 1
            if cmd in "Zz":
                continue
        if cmd == "M":
            cx, cy = float(tokens[idx]), float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
            cmd = "L"
        elif cmd == "m":
            cx += float(tokens[idx])
            cy += float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
            cmd = "l"
        elif cmd == "L":
            cx, cy = float(tokens[idx]), float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
        elif cmd == "l":
            cx += float(tokens[idx])
            cy += float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
        elif cmd == "H":
            cx = float(tokens[idx])
            pts.append((cx, cy))
            idx += 1
        elif cmd == "h":
            cx += float(tokens[idx])
            pts.append((cx, cy))
            idx += 1
        elif cmd == "V":
            cy = float(tokens[idx])
            pts.append((cx, cy))
            idx += 1
        elif cmd == "v":
            cy += float(tokens[idx])
            pts.append((cx, cy))
            idx += 1
        else:
            idx += 1

    if len(pts) < 3:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    return (x_min, y_min, x_max - x_min, y_max - y_min)


def parse_line_path(d: str) -> list[tuple[float, float]]:
    tokens = _PATH_TOKEN_RE.findall(d or "")
    pts: list[tuple[float, float]] = []
    idx = 0
    cmd = ""
    cx, cy = 0.0, 0.0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok in "MmLlHhVvZz":
            cmd = tok
            idx += 1
            if cmd in "Zz":
                continue
        if cmd == "M":
            cx, cy = float(tokens[idx]), float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
            cmd = "L"
        elif cmd == "L":
            cx, cy = float(tokens[idx]), float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
        elif cmd == "m":
            cx += float(tokens[idx])
            cy += float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
            cmd = "l"
        elif cmd == "l":
            cx += float(tokens[idx])
            cy += float(tokens[idx + 1])
            pts.append((cx, cy))
            idx += 2
        else:
            idx += 1
    return pts
