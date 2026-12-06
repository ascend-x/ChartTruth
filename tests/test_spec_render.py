from __future__ import annotations

import pytest
from PIL import Image

from charttruth.render import degrade_image, render_clean_png, render_svg
from charttruth.sampler import sample_specs
from charttruth.spec import AxisSpec, ChartSpec, Series


def test_spec_validators_reject_invalid() -> None:
    with pytest.raises(ValueError):
        ChartSpec(
            spec_id="bad1",
            chart_type="bar",
            context_id="revenue",
            title="Bad",
            categories=["A", "A"],
            series=[Series(name="S", values=[10.0, 20.0])],
            x_axis=AxisSpec(title="X"),
            y_axis=AxisSpec(title="Y"),
            seed=1,
        )
    with pytest.raises(ValueError):
        ChartSpec(
            spec_id="bad2",
            chart_type="bar",
            context_id="revenue",
            title="Bad Log",
            categories=["A", "B"],
            series=[Series(name="S", values=[-5.0, 20.0])],
            x_axis=AxisSpec(title="X"),
            y_axis=AxisSpec(title="Y", scale="log"),
            seed=1,
        )


def test_svg_rendering_is_byte_identical_across_runs() -> None:
    specs, _ = sample_specs(7, split_seed=2026)
    for spec in specs:
        svg_a = render_svg(spec)
        svg_b = render_svg(spec)
        assert svg_a == svg_b, f"Non-deterministic SVG for {spec.chart_type}"


def test_degrade_tiers_and_legibility_guard(tmp_path) -> None:
    specs, _ = sample_specs(2, split_seed=42)
    svg = render_svg(specs[0])
    clean_png = tmp_path / "clean.png"
    render_clean_png(svg, clean_png, scale=2.0)

    mild_info = degrade_image(clean_png, tmp_path / "mild", tier="mild", seed=42)
    assert mild_info["effective_tier"] == "mild"
    assert Image.open(mild_info["output_path"]).size == Image.open(clean_png).size

    hard_info = degrade_image(clean_png, tmp_path / "hard", tier="hard", seed=42, base_font_pt=11.0, clean_scale=2.0)
    assert hard_info["effective_tier"] == "hard"

    # Tiny font triggers legibility guard downgrade from hard -> mild
    guarded = degrade_image(clean_png, tmp_path / "guarded", tier="hard", seed=42, base_font_pt=4.0, clean_scale=2.0)
    assert guarded["effective_tier"] == "mild"
    assert guarded["downgraded_from"] == "hard"
