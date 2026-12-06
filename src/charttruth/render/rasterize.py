from __future__ import annotations

from pathlib import Path

import vl_convert as vlc


def render_clean_png(svg: str, out_path: Path, scale: float = 2.0) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    png_bytes = vlc.svg_to_png(svg, scale=scale)
    out_path.write_bytes(png_bytes)
    return out_path
