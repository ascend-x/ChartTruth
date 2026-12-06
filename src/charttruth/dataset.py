from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import vl_convert as vlc
import yaml
from jinja2 import Environment, FileSystemLoader

from .metamorphic import generate_metamorphic_items
from .probes import build_decomposition_probes
from .questions import dual_path_answers_match, generate_questions_for_chart
from .render import degrade_image, render_clean_png, render_svg
from .sampler import format_coverage_table, sample_specs
from .spec import ChartSpec, QuestionItem
from .verify import check_raster_consistency, verify_svg

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "dataset.yaml"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _config_hash(cfg: dict[str, Any], split: str, count: int, seed: int) -> str:
    payload = json.dumps({"cfg": cfg, "split": split, "count": count, "seed": seed}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def generate_dataset(
    split: str,
    out_dir: Path,
    count: int | None = None,
    config_path: Path | None = None,
    include_tier_b: bool = True,
    metamorphic_limit: int = 80,
    samples_dir: Path | None = None,
) -> dict[str, Any]:
    cfg_file = config_path or DEFAULT_CONFIG_PATH
    cfg = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
    split_cfg = cfg.get(split, {})
    seed = int(split_cfg.get("seed", 2026 if split == "dev" else 6042026))
    target_count = int(count or split_cfg.get("count", 60 if split == "dev" else 400))
    chart_types = tuple(cfg.get("chart_types", ("bar", "hbar", "gbar", "line", "scatter", "sbar", "mline")))
    tol_cfg = cfg.get("tolerance", {})
    max_err_threshold = float(tol_cfg.get("svg_max_err_frac", 0.005))
    min_r2 = float(tol_cfg.get("axis_min_r2", 0.999))
    raster_max_px = float(tol_cfg.get("raster_max_err_px", 1.5))

    if out_dir.exists():
        shutil.rmtree(out_dir / "images", ignore_errors=True)
        shutil.rmtree(out_dir / "svg", ignore_errors=True)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    (out_dir / "svg").mkdir(parents=True, exist_ok=True)

    c_hash = _config_hash(cfg, split, target_count, seed)
    specs, coverage = sample_specs(target_count, seed, chart_types=chart_types)

    all_items: list[QuestionItem] = []
    rejects: list[dict[str, Any]] = []
    verified_specs: list[ChartSpec] = []
    main_items_by_spec: dict[str, list[QuestionItem]] = {}
    raster_errors: list[float] = []
    svg_errors: list[float] = []

    for spec_idx, spec in enumerate(specs):
        svg = render_svg(spec)
        svg_path = out_dir / "svg" / f"{spec.spec_id}.svg"
        svg_path.write_text(svg, encoding="utf-8")

        outcome = verify_svg(svg, spec, max_err_threshold=max_err_threshold, min_r2=min_r2)
        if not outcome.report.ok:
            rejects.append(
                {
                    "stage": "svg_verify",
                    "spec_id": spec.spec_id,
                    "chart_type": spec.chart_type,
                    "reason": outcome.report.reason,
                    "max_err_frac": outcome.report.max_err_frac,
                    "r2": outcome.report.r2,
                }
            )
            continue

        clean_png = out_dir / "images" / f"{spec.spec_id}_clean.png"
        render_clean_png(svg, clean_png, scale=2.0)
        raster_ok, raster_px = check_raster_consistency(
            str(clean_png), svg, spec, scale=2.0, max_err_px=raster_max_px
        )
        raster_errors.append(raster_px)
        if not raster_ok:
            rejects.append(
                {
                    "stage": "raster_consistency",
                    "spec_id": spec.spec_id,
                    "chart_type": spec.chart_type,
                    "reason": f"raster_mismatch_px:{raster_px}",
                    "raster_consistency_px": raster_px,
                }
            )
            continue

        svg_errors.append(outcome.report.max_err_frac)
        ver_dict = outcome.report.model_copy(update={"raster_consistency_px": raster_px}).model_dump(mode="json")
        verified_specs.append(spec)

        # Degrade once per chart tier (deterministic by spec.seed)
        tier = spec.difficulty.raster_tier if spec.difficulty else "clean"
        degraded_base = out_dir / "images" / spec.spec_id
        deg_info = degrade_image(clean_png, degraded_base, tier=tier, seed=spec.seed)
        final_img_path = Path(deg_info["output_path"])
        if final_img_path != clean_png and clean_png.exists():
            clean_png.unlink()
        img_sha = _sha256_file(final_img_path)
        rel_img_path = str(final_img_path.relative_to(out_dir))
        rel_svg_path = str(svg_path.relative_to(out_dir))
        deg_prov = {k: v for k, v in deg_info.items() if k != "output_path"}
        deg_prov["filename"] = final_img_path.name

        generated_qs = generate_questions_for_chart(
            spec, tick_step=outcome.report.tick_step, include_tier_b=include_tier_b
        )
        spec_main_items: list[QuestionItem] = []

        for q_idx, gq in enumerate(generated_qs):
            try:
                measured_gold = gq.recompute_from_measured(outcome.measured)
            except Exception as exc:
                rejects.append(
                    {
                        "stage": "dual_path",
                        "spec_id": spec.spec_id,
                        "question_type": gq.question_type,
                        "reason": f"recompute_error:{exc}",
                    }
                )
                continue

            if not dual_path_answers_match(gq.gold, measured_gold, gq.answer_type, gq.tolerance):
                rejects.append(
                    {
                        "stage": "dual_path",
                        "spec_id": spec.spec_id,
                        "question_type": gq.question_type,
                        "reason": f"gold_mismatch:spec={gq.gold}!~measured={measured_gold}",
                    }
                )
                continue

            item_id = hashlib.sha1(f"{c_hash}:{spec_idx}:{q_idx}:{gq.question_type}".encode()).hexdigest()[:16]
            diff_dict = spec.difficulty.model_dump(mode="json") if spec.difficulty else {}
            diff_dict["effective_raster_tier"] = deg_info["effective_tier"]

            item = QuestionItem(
                item_id=item_id,
                group_id=spec.spec_id,
                role="main",
                spec_id=spec.spec_id,
                chart_type=spec.chart_type,
                question_type=gq.question_type,
                paraphrase_idx=gq.paraphrase_idx,
                question=gq.question,
                answer_type=gq.answer_type,  # type: ignore[arg-type]
                gold=gq.gold,
                tolerance=gq.tolerance,
                tolerance_rel=gq.tolerance_rel,
                verified=True,
                categories=list(spec.categories),
                series_names=[s.name for s in spec.series],
                difficulty=diff_dict,
                image_path=rel_img_path,
                image_sha256=img_sha,
                svg_path=rel_svg_path,
                verifier=ver_dict,
                provenance={
                    "seed": seed,
                    "index": spec_idx,
                    "config_hash": c_hash,
                    "degradation": deg_prov,
                    "versions": {"vl_convert": getattr(vlc, "__version__", "unknown")},
                },
            )
            all_items.append(item)
            spec_main_items.append(item)

            if include_tier_b and "operands" in gq.metadata:
                probes = build_decomposition_probes(
                    parent_item=item,
                    spec=spec,
                    tick_step=outcome.report.tick_step,
                    operands=list(gq.metadata["operands"]),
                    series_name=str(gq.metadata.get("series", spec.series[0].name)),
                )
                all_items.extend(probes)

        main_items_by_spec[spec.spec_id] = spec_main_items

    if include_tier_b and metamorphic_limit > 0:
        meta_items = generate_metamorphic_items(
            verified_specs, main_items_by_spec, out_dir=out_dir, limit=metamorphic_limit
        )
        all_items.extend(meta_items)

    items_path = out_dir / "items.jsonl"
    with items_path.open("w", encoding="utf-8") as handle:
        for item in all_items:
            handle.write(json.dumps(item.model_dump(mode="json"), sort_keys=True) + "\n")

    rejects_path = out_dir / "rejects.jsonl"
    with rejects_path.open("w", encoding="utf-8") as handle:
        for rej in rejects:
            handle.write(json.dumps(rej, sort_keys=True) + "\n")

    svg_hashes = {p.name: _sha256_file(p) for p in sorted((out_dir / "svg").glob("*.svg"))}
    cov_table = format_coverage_table(coverage)
    role_counts: dict[str, int] = {}
    qtype_counts: dict[str, int] = {}
    for item in all_items:
        role_counts[item.role] = role_counts.get(item.role, 0) + 1
        qtype_counts[item.question_type] = qtype_counts.get(item.question_type, 0) + 1

    manifest = {
        "schema_version": "2.0",
        "split": split,
        "seed": seed,
        "config_hash": c_hash,
        "requested_charts": target_count,
        "verified_charts": len(verified_specs),
        "rejected_events": len(rejects),
        "total_items": len(all_items),
        "role_counts": role_counts,
        "question_type_counts": dict(sorted(qtype_counts.items())),
        "coverage": cov_table,
        "mean_svg_err_frac": round(sum(svg_errors) / max(len(svg_errors), 1), 6),
        "max_svg_err_frac": round(max(svg_errors, default=0.0), 6),
        "max_raster_consistency_px": round(max(raster_errors, default=0.0), 3),
        "items_sha256": _sha256_file(items_path),
        "rejects_sha256": _sha256_file(rejects_path),
        "svg_bundle_sha256": hashlib.sha256(
            json.dumps(svg_hashes, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_dataset_card(out_dir / "DATASET_CARD.md", manifest)

    if samples_dir is not None:
        export_samples(all_items, rejects, samples_dir, base_dir=out_dir)

    return manifest


def _write_dataset_card(path: Path, manifest: dict[str, Any]) -> None:
    if (TEMPLATES_DIR / "dataset_card.md.j2").exists():
        env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
        tmpl = env.get_template("dataset_card.md.j2")
        path.write_text(tmpl.render(manifest=manifest), encoding="utf-8")
        return
    lines = [
        f"# Dataset Card — ChartTruth ({manifest['split']})",
        "",
        f"- **Schema Version:** {manifest['schema_version']}",
        f"- **Seed / Config Hash:** `{manifest['seed']}` / `{manifest['config_hash']}`",
        f"- **Verified Charts:** {manifest['verified_charts']} / {manifest['requested_charts']}",
        f"- **Total Items:** {manifest['total_items']} (`{manifest['role_counts']}`)",
        f"- **Rejected Events:** {manifest['rejected_events']}",
        f"- **Max SVG Geometry Error:** {manifest['max_svg_err_frac']:.6f}",
        f"- **Max Raster Consistency Error:** {manifest['max_raster_consistency_px']} px",
        f"- **Items SHA-256:** `{manifest['items_sha256']}`",
        f"- **SVG Bundle SHA-256:** `{manifest['svg_bundle_sha256']}`",
        "",
        "## Coverage",
        "```json",
        json.dumps(manifest["coverage"], indent=2),
        "```",
        "",
        "## Intended Use & Limitations",
        "- Synthetic business charts for diagnostic evaluation of multimodal chart reasoning.",
        "- Not intended as real financial data; tolerances reflect pixel/tick resolution.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_samples(
    items: list[QuestionItem],
    rejects: list[dict[str, Any]],
    samples_dir: Path,
    base_dir: Path | None = None,
    limit: int = 40,
) -> None:
    if samples_dir.exists():
        shutil.rmtree(samples_dir, ignore_errors=True)
    (samples_dir / "images").mkdir(parents=True, exist_ok=True)
    (samples_dir / "svg").mkdir(parents=True, exist_ok=True)

    # Pick diverse sample items across chart_type and question_type
    chosen: list[QuestionItem] = []
    seen_pairs: set[tuple[str, str]] = set()
    for it in items:
        pair = (it.chart_type, it.question_type)
        if pair not in seen_pairs:
            chosen.append(it)
            seen_pairs.add(pair)
        if len(chosen) >= limit:
            break
    if len(chosen) < limit:
        chosen_ids = {c.item_id for c in chosen}
        for it in items:
            if it.item_id not in chosen_ids:
                chosen.append(it)
            if len(chosen) >= limit:
                break

    sample_rows: list[dict[str, Any]] = []
    for it in chosen:
        src_img = (base_dir / it.image_path) if (base_dir is not None and not Path(it.image_path).is_absolute()) else Path(it.image_path)
        src_svg = (base_dir / it.svg_path) if (base_dir is not None and not Path(it.svg_path).is_absolute()) else Path(it.svg_path)
        dst_img = samples_dir / "images" / src_img.name
        dst_svg = samples_dir / "svg" / src_svg.name
        if src_img.exists():
            shutil.copy2(src_img, dst_img)
        if src_svg.exists():
            shutil.copy2(src_svg, dst_svg)
        d = it.model_dump(mode="json")
        d["image_path"] = f"images/{src_img.name}"
        d["svg_path"] = f"svg/{src_svg.name}"
        sample_rows.append(d)

    with (samples_dir / "items.jsonl").open("w", encoding="utf-8") as handle:
        for row in sample_rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    with (samples_dir / "verification_rejects.jsonl").open("w", encoding="utf-8") as handle:
        for rej in rejects:
            handle.write(json.dumps(rej, sort_keys=True) + "\n")
