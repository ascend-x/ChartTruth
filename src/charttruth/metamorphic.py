from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .render import render_clean_png, render_svg
from .spec import AxisSpec, ChartSpec, QuestionItem, Series
from .verify import verify_svg

ALT_PALETTE = ["#7c3aed", "#059669", "#ea580c", "#0891b2"]


def _apply_transform(spec: ChartSpec, relation: str) -> tuple[ChartSpec, float] | None:
    if relation == "REORDER":
        idx_order = list(reversed(range(len(spec.categories))))
        new_cats = [spec.categories[i] for i in idx_order]
        new_series = [
            Series(
                name=s.name,
                values=[s.values[i] for i in idx_order],
                x_values=[s.x_values[i] for i in idx_order] if s.x_values else None,
            )
            for s in spec.series
        ]
        new_spec = spec.model_copy(
            update={
                "spec_id": f"{spec.spec_id}-reord",
                "categories": new_cats,
                "series": new_series,
            }
        )
        return new_spec, 1.0

    if relation == "RECOLOR":
        new_spec = spec.model_copy(
            update={
                "spec_id": f"{spec.spec_id}-recol",
                "palette": ALT_PALETTE[: len(spec.palette)],
            }
        )
        return new_spec, 1.0

    if relation == "FONT_RESIZE":
        new_spec = spec.model_copy(
            update={
                "spec_id": f"{spec.spec_id}-font",
                "size": (spec.size[0] + 60, spec.size[1] + 40),
            }
        )
        return new_spec, 1.0

    if relation == "SWAP_ORIENTATION":
        if spec.chart_type not in ("bar", "hbar"):
            return None
        target_type = "hbar" if spec.chart_type == "bar" else "bar"
        new_spec = spec.model_copy(
            update={
                "spec_id": f"{spec.spec_id}-swap",
                "chart_type": target_type,
                "label_rotation": 0,
            }
        )
        return new_spec, 1.0

    if relation == "SCALE_VALUES":
        if spec.chart_type == "scatter":
            return None
        factor = 2.0
        new_series = [
            Series(
                name=s.name,
                values=[round(v * factor, 3) for v in s.values],
                x_values=s.x_values,
            )
            for s in spec.series
        ]
        new_dom = (
            (round(spec.y_axis.domain[0] * factor, 3), round(spec.y_axis.domain[1] * factor, 3))
            if spec.y_axis.domain
            else None
        )
        new_ref = round(spec.reference_line * factor, 3) if spec.reference_line is not None else None
        new_extras = [round(v * factor, 3) for v in spec.extra_reference_lines]
        new_spec = spec.model_copy(
            update={
                "spec_id": f"{spec.spec_id}-scale",
                "series": new_series,
                "y_axis": AxisSpec(
                    title=spec.y_axis.title,
                    scale=spec.y_axis.scale,
                    truncated=spec.y_axis.truncated,
                    domain=new_dom,
                    number_format=spec.y_axis.number_format,
                ),
                "reference_line": new_ref,
                "extra_reference_lines": new_extras,
            }
        )
        return new_spec, factor

    return None


def generate_metamorphic_items(
    base_specs: list[ChartSpec],
    base_items_by_spec: dict[str, list[QuestionItem]],
    out_dir: Path,
    limit: int = 80,
) -> list[QuestionItem]:
    """Generate verified metamorphic variants from base specs and items."""
    relations = ("REORDER", "RECOLOR", "FONT_RESIZE", "SWAP_ORIENTATION", "SCALE_VALUES")
    meta_items: list[QuestionItem] = []
    rel_idx = 0

    for spec in base_specs:
        if len(meta_items) >= limit:
            break
        candidates = [
            it
            for it in base_items_by_spec.get(spec.spec_id, [])
            if it.role == "main" and it.question_type in ("READ", "EXTREMUM", "COMPARE", "COMPUTE_DIFF")
        ]
        if not candidates:
            continue
        base_item = candidates[0]
        relation = relations[rel_idx % len(relations)]
        rel_idx += 1

        transformed = _apply_transform(spec, relation)
        if transformed is None:
            relation = "RECOLOR"
            transformed = _apply_transform(spec, relation)
        if transformed is None:
            continue

        new_spec, scale_factor = transformed
        svg = render_svg(new_spec)
        ver = verify_svg(svg, new_spec)
        if not ver.report.ok:
            continue

        svg_path = out_dir / "svg" / f"{new_spec.spec_id}.svg"
        svg_path.parent.mkdir(parents=True, exist_ok=True)
        svg_path.write_text(svg, encoding="utf-8")
        png_path = out_dir / "images" / f"{new_spec.spec_id}.png"
        render_clean_png(svg, png_path)
        sha = hashlib.sha256(png_path.read_bytes()).hexdigest()

        new_gold = base_item.gold
        new_tol = base_item.tolerance
        question_text = base_item.question
        if relation == "SCALE_VALUES":
            if base_item.answer_type == "number":
                new_gold = round(float(base_item.gold) * scale_factor, 4)
                if new_tol is not None:
                    new_tol = round(float(new_tol) * scale_factor, 6)
            elif base_item.question_type == "COUNT_THRESH" and spec.reference_line is not None:
                question_text = re.sub(
                    re.escape(str(spec.reference_line)),
                    str(new_spec.reference_line),
                    question_text,
                )

        meta_items.append(
            QuestionItem(
                item_id=f"{base_item.item_id}-meta-{relation.lower()}",
                group_id=base_item.item_id,
                role="metamorphic",
                metamorphic_relation=relation,
                parent_item_id=base_item.item_id,
                spec_id=new_spec.spec_id,
                chart_type=new_spec.chart_type,
                question_type=base_item.question_type,
                paraphrase_idx=base_item.paraphrase_idx,
                question=question_text,
                answer_type=base_item.answer_type,
                gold=new_gold,
                tolerance=new_tol,
                tolerance_rel=base_item.tolerance_rel,
                verified=True,
                categories=list(new_spec.categories),
                series_names=[s.name for s in new_spec.series],
                difficulty={**base_item.difficulty, "raster_tier": "clean"},
                image_path=str(png_path.relative_to(out_dir)),
                image_sha256=sha,
                svg_path=str(svg_path.relative_to(out_dir)),
                verifier=ver.report.model_dump(mode="json"),
                provenance={
                    **base_item.provenance,
                    "metamorphic_relation": relation,
                    "parent_item_id": base_item.item_id,
                    "scale_factor": scale_factor,
                },
            )
        )
    return meta_items


def compute_metamorphic_consistency(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Compute consistency rate per model & relation where metamorphic answer matches transformed rule."""
    by_model: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_model.setdefault(str(r["model"]), []).append(r)

    summary: dict[str, dict[str, Any]] = {}
    for model, m_rows in by_model.items():
        main_by_id = {str(r["item_id"]): r for r in m_rows if r.get("role") == "main"}
        by_rel: dict[str, list[bool]] = {}
        for r in m_rows:
            if r.get("role") != "metamorphic":
                continue
            rel = str(r.get("metamorphic_relation") or "UNKNOWN")
            parent = main_by_id.get(str(r.get("parent_item_id") or ""))
            if parent is None:
                continue
            # Consistent if both parent and variant are graded consistently or variant obeys rule when parent is right
            consistent = bool(r["correct"]) if bool(parent["correct"]) else (
                str(r.get("parsed_answer")) == str(parent.get("parsed_answer"))
                if rel != "SCALE_VALUES"
                else bool(r["correct"])
            )
            by_rel.setdefault(rel, []).append(consistent)
        rel_scores = {
            rel: {"consistency": round(sum(vals) / len(vals), 4), "n": len(vals)}
            for rel, vals in sorted(by_rel.items())
        }
        all_vals = [v for vals in by_rel.values() for v in vals]
        summary[model] = {
            "overall_consistency": round(sum(all_vals) / max(len(all_vals), 1), 4),
            "n": len(all_vals),
            "by_relation": rel_scores,
        }
    return summary
