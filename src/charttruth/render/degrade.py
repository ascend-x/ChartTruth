from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter


def estimate_min_label_height_px(base_font_pt: float, scale_factor: float) -> float:
    return base_font_pt * scale_factor


def degrade_image(
    input_path: Path,
    output_path: Path,
    tier: str,
    seed: int,
    base_font_pt: float = 11.0,
    clean_scale: float = 2.0,
) -> dict[str, Any]:
    """Degrade a clean verified raster according to tier, enforcing a >=6px legibility guard."""
    image = Image.open(input_path).convert("RGB")
    effective_tier = tier
    downgraded_from: str | None = None

    # Legibility guard: if hard downscale (0.5x) would push smallest label below 6px tall, downgrade to mild.
    if effective_tier == "hard":
        min_height_after_hard = estimate_min_label_height_px(base_font_pt, clean_scale * 0.5)
        if min_height_after_hard < 6.0:
            downgraded_from = "hard"
            effective_tier = "mild"

    params: dict[str, Any] = {
        "requested_tier": tier,
        "effective_tier": effective_tier,
        "downgraded_from": downgraded_from,
        "seed": seed,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if effective_tier == "mild":
        blurred = image.filter(ImageFilter.GaussianBlur(radius=0.6))
        out = output_path.with_suffix(".jpg")
        blurred.save(out, format="JPEG", quality=70)
        params.update({"blur_sigma": 0.6, "jpeg_quality": 70, "output_path": str(out)})
        return params

    if effective_tier == "hard":
        rng = np.random.default_rng(seed)
        w, h = image.size
        small = image.resize((max(1, w // 2), max(1, h // 2)), Image.Resampling.BILINEAR)
        restored = small.resize((w, h), Image.Resampling.BILINEAR)
        blurred = restored.filter(ImageFilter.GaussianBlur(radius=1.0))
        angle = float(rng.choice([-1.5, 1.5]))
        rotated = blurred.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=(255, 255, 255))
        arr = np.asarray(rotated, dtype=np.float32)
        noise = rng.normal(loc=0.0, scale=6.0, size=arr.shape).astype(np.float32)
        noisy = np.clip(arr + noise, 0, 255).astype(np.uint8)
        out = output_path.with_suffix(".jpg")
        Image.fromarray(noisy).save(out, format="JPEG", quality=40)
        params.update(
            {
                "downscale": 0.5,
                "blur_sigma": 1.0,
                "noise_sigma": 6.0,
                "rotation_deg": angle,
                "jpeg_quality": 40,
                "output_path": str(out),
            }
        )
        return params

    out = output_path.with_suffix(".png")
    image.save(out, format="PNG", optimize=False)
    params.update({"output_path": str(out)})
    return params
