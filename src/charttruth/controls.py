from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .grade import grade_prediction
from .models import evaluate_items_with_model
from .spec import EvalResult
from .taxonomy import classify_failure_mode


def _select_control_subset(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    main_items = [it for it in items if it.get("role") == "main"]
    return main_items[:limit]


def _pick_mismatched_images(subset: list[dict[str, Any]], data_dir: Path | None = None) -> dict[str, Path]:
    """Pair each item with an image from another chart whose categories differ."""
    overrides: dict[str, Path] = {}
    n = len(subset)

    def _resolve(p_str: str) -> Path:
        p = Path(p_str)
        return (data_dir / p) if (data_dir is not None and not p.exists()) else p

    for i, item in enumerate(subset):
        my_cats = set(item.get("categories") or [])
        chosen: Path | None = None
        for offset in range(1, n):
            cand = subset[(i + offset) % n]
            if cand["spec_id"] != item["spec_id"] and set(cand.get("categories") or []) != my_cats:
                chosen = _resolve(cand["image_path"])
                break
        if chosen is None and n > 1:
            chosen = _resolve(subset[(i + 1) % n]["image_path"])
        if chosen is not None:
            overrides[item["item_id"]] = chosen
    return overrides


def run_controls(
    items: list[dict[str, Any]],
    models: list[str],
    results_dir: Path,
    blind_limit: int = 200,
    mismatched_limit: int = 200,
    paraphrase_limit: int = 100,
    cache_dir: Path | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    results_dir.mkdir(parents=True, exist_ok=True)
    blind_items = _select_control_subset(items, blind_limit)
    mismatch_items = _select_control_subset(items, mismatched_limit)
    para_items = _select_control_subset(items, paraphrase_limit)
    mismatch_overrides = _pick_mismatched_images(mismatch_items, data_dir=data_dir)

    control_rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"blind": {}, "mismatched": {}, "paraphrase": {}}

    for model_id in models:
        # 1. Blind control (no image)
        blind_calls = evaluate_items_with_model(model_id, blind_items, cache_dir=cache_dir, blind=True)
        b_ok = 0
        for item, call in zip(blind_items, blind_calls):
            g = grade_prediction(item, call.parsed_answer)
            b_ok += int(g.correct)
            res = _build_eval_row(item, call, g, blind=True, mismatched=False, control_type="blind")
            control_rows.append(res)
        summary["blind"][model_id] = {"accuracy": round(b_ok / max(len(blind_items), 1), 4), "n": len(blind_items)}

        # 2. Mismatched-image control
        mm_calls = evaluate_items_with_model(
            model_id,
            mismatch_items,
            cache_dir=cache_dir,
            mismatched=True,
            image_overrides=mismatch_overrides,
            data_dir=data_dir,
        )
        mm_ok = 0
        confident_prior_hits = 0
        for item, call in zip(mismatch_items, mm_calls):
            g = grade_prediction(item, call.parsed_answer)
            mm_ok += int(g.correct)
            if not call.refusal and (call.confidence or 0.0) >= 0.7:
                confident_prior_hits += 1
            res = _build_eval_row(item, call, g, blind=False, mismatched=True, control_type="mismatched")
            control_rows.append(res)
        summary["mismatched"][model_id] = {
            "accuracy": round(mm_ok / max(len(mismatch_items), 1), 4),
            "confident_non_refusal_rate": round(confident_prior_hits / max(len(mismatch_items), 1), 4),
            "n": len(mismatch_items),
        }

        # 3. Prompt paraphrase sensitivity (3 system prompt variants)
        variant_accs: dict[str, float] = {}
        for v in (0, 1, 2):
            p_calls = evaluate_items_with_model(model_id, para_items, cache_dir=cache_dir, variant=v, data_dir=data_dir)
            p_ok = 0
            for item, call in zip(para_items, p_calls):
                g = grade_prediction(item, call.parsed_answer)
                p_ok += int(g.correct)
                res = _build_eval_row(
                    item, call, g, blind=False, mismatched=False, control_type=f"paraphrase_v{v}", variant=v
                )
                control_rows.append(res)
            variant_accs[f"v{v}"] = round(p_ok / max(len(para_items), 1), 4)
        spread = round(max(variant_accs.values()) - min(variant_accs.values()), 4) if variant_accs else 0.0
        summary["paraphrase"][model_id] = {
            "variants": variant_accs,
            "spread": spread,
            "n": len(para_items),
        }

    out_jsonl = results_dir / "controls.jsonl"
    with out_jsonl.open("w", encoding="utf-8") as handle:
        for row in control_rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    (results_dir / "controls_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def _build_eval_row(
    item: dict[str, Any],
    call: Any,
    grade_out: Any,
    blind: bool,
    mismatched: bool,
    control_type: str,
    variant: int = 0,
) -> dict[str, Any]:
    diff = item.get("difficulty") or {}
    failure_mode = classify_failure_mode(item, call, grade_out)
    return EvalResult(
        model=call.model,
        item_id=item["item_id"],
        group_id=item["group_id"],
        role="control",
        control_type=control_type,
        spec_id=item["spec_id"],
        chart_type=item["chart_type"],
        question_type=item["question_type"],
        answer_type=item["answer_type"],
        gold=item["gold"],
        raw_response=call.raw_response,
        parsed_answer=call.parsed_answer,
        confidence=call.confidence,
        correct=grade_out.correct,
        rel_err=grade_out.rel_err,
        lcs_score=grade_out.lcs_score,
        format_error=call.format_error,
        refusal=call.refusal,
        failure_mode=failure_mode,
        latency_ms=call.latency_ms,
        cost_usd=call.cost_usd,
        prompt_tokens=call.prompt_tokens,
        completion_tokens=call.completion_tokens,
        prompt_variant=variant,
        blind=blind,
        mismatched=mismatched,
        difficulty_score=float(diff.get("score", 0.0)),
        raster_tier=str(diff.get("raster_tier", "clean")),
        axis_mode=str(diff.get("axis", "linear_zero")),
        data_labels=bool(diff.get("data_labels", False)),
        n_items=int(diff.get("n_items", 0)),
        min_gap_level=float(diff.get("min_gap_level", 0.0)),
        label_rotation=int(diff.get("label_rotation", 0)),
        legend_similarity=str(diff.get("legend_similarity", "none")),
        distractors=int(diff.get("distractors", 0)),
    ).model_dump(mode="json")
