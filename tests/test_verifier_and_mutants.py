from __future__ import annotations

import re

from lxml import etree

from charttruth.render import render_clean_png, render_svg
from charttruth.sampler import sample_specs
from charttruth.spec import Series
from charttruth.verify import check_raster_consistency, verify_svg


def test_all_seven_chart_types_verify_cleanly(tmp_path) -> None:
    specs, _ = sample_specs(14, split_seed=2026)
    for spec in specs:
        svg = render_svg(spec)
        outcome = verify_svg(svg, spec)
        assert outcome.report.ok, f"{spec.chart_type} failed: {outcome.report}"
        assert outcome.report.max_err_frac <= 0.005
        png = tmp_path / f"{spec.spec_id}.png"
        render_clean_png(svg, png)
        r_ok, r_px = check_raster_consistency(str(png), svg, spec)
        assert r_ok, f"Raster consistency failed for {spec.chart_type}: {r_px}px"


def test_aria_stripping_prevents_circular_verification() -> None:
    specs, _ = sample_specs(1, split_seed=101, chart_types=("bar",))
    spec = specs[0]
    svg = render_svg(spec)
    poisoned = re.sub(r'aria-label="[^"]*"', 'aria-label="category: FAKE; value: 999999"', svg)
    outcome = verify_svg(poisoned, spec)
    assert outcome.report.ok


def _to_svg_str(root: etree._Element) -> str:
    return etree.tostring(root, encoding="unicode")


def test_verifier_mutation_kill_rate() -> None:
    specs, _ = sample_specs(5, split_seed=777, chart_types=("bar",))
    total_mutants = 0
    killed = 0
    survivors: list[str] = []

    for spec in specs:
        svg = render_svg(spec)
        assert verify_svg(svg, spec).report.ok

        # Mutant 1: Change a Y-axis tick label text
        r1 = etree.fromstring(svg.encode())
        y_labels = r1.xpath(
            './/*[contains(@class, "role-axis") and .//*[contains(@class, "role-axis-tick")]/*[local-name()="line" and @x2="-5"]]//*[contains(@class, "role-axis-label")]//*[local-name()="text"]'
        )
        assert y_labels
        y_labels[-1].text = "9876.5"
        total_mutants += 1
        if not verify_svg(_to_svg_str(r1), spec).report.ok:
            killed += 1
        else:
            survivors.append(f"{spec.spec_id}:tick_label")

        # Mutant 2: Swap two X-axis category labels
        r2 = etree.fromstring(svg.encode())
        x_labels = r2.xpath(
            './/*[contains(@class, "role-axis") and .//*[contains(@class, "role-axis-tick")]/*[local-name()="line" and @y2="5"]]//*[contains(@class, "role-axis-label")]//*[local-name()="text"]'
        )
        assert len(x_labels) >= 2
        x_labels[0].text, x_labels[1].text = x_labels[1].text, x_labels[0].text
        total_mutants += 1
        if not verify_svg(_to_svg_str(r2), spec).report.ok:
            killed += 1
        else:
            survivors.append(f"{spec.spec_id}:swap_cats")

        # Mutant 3: Delete one bar mark path
        r3 = etree.fromstring(svg.encode())
        bars = r3.xpath('.//*[contains(@class, "mark-rect")]//*[local-name()="path"]')
        assert bars
        bars[0].getparent().remove(bars[0])
        total_mutants += 1
        if not verify_svg(_to_svg_str(r3), spec).report.ok:
            killed += 1
        else:
            survivors.append(f"{spec.spec_id}:delete_bar")

        # Mutant 4: Stretch first bar height by +15px (move top y up by 15px)
        r4 = etree.fromstring(svg.encode())
        bars4 = r4.xpath('.//*[contains(@class, "mark-rect")]//*[local-name()="path"]')
        d_orig = bars4[0].get("d") or ""
        bars4[0].set(
            "d",
            re.sub(r"^(M[^,]+,)([0-9.]+)(h)", lambda m: f"{m.group(1)}{float(m.group(2)) - 15.0:.3f}{m.group(3)}", d_orig),
        )
        total_mutants += 1
        if not verify_svg(_to_svg_str(r4), spec).report.ok:
            killed += 1
        else:
            survivors.append(f"{spec.spec_id}:stretch_bar")

        # Mutant 5: Alter spec value by +15%
        new_vals = [round(v * 1.15, 2) if i == 0 else v for i, v in enumerate(spec.series[0].values)]
        altered_spec = spec.model_copy(
            update={
                "series": [Series(name=spec.series[0].name, values=new_vals)],
                "y_axis": spec.y_axis.model_copy(
                    update={"domain": (spec.y_axis.domain[0], max(new_vals) * 1.2)}  # type: ignore[index]
                ),
            }
        )
        total_mutants += 1
        if not verify_svg(svg, altered_spec).report.ok:
            killed += 1
        else:
            survivors.append(f"{spec.spec_id}:altered_spec")

        # Mutant 6: Shift Y-axis group transform vertically by +18px
        r6 = etree.fromstring(svg.encode())
        y_axis_groups = r6.xpath(
            './/*[contains(@class, "role-axis") and .//*[contains(@class, "role-axis-tick")]/*[local-name()="line" and @x2="-5"]]'
        )
        assert y_axis_groups
        y_inner = y_axis_groups[0].find("./{http://www.w3.org/2000/svg}g")
        if y_inner is None:
            y_inner = list(y_axis_groups[0])[0]
        y_inner.set("transform", "translate(0.5, 18.5)")
        total_mutants += 1
        if not verify_svg(_to_svg_str(r6), spec).report.ok:
            killed += 1
        else:
            survivors.append(f"{spec.spec_id}:shift_y_axis")

    kill_rate = killed / total_mutants
    assert kill_rate >= 0.95, f"Mutation kill rate too low: {killed}/{total_mutants} ({kill_rate:.1%}), survivors={survivors}"
