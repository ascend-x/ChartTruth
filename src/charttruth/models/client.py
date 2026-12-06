from __future__ import annotations

import asyncio
import base64
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
import litellm
from tenacity import retry, stop_after_attempt, wait_exponential

from ..parse import parse_model_response
from .cache import ResponseCache
from .mock import MockModel
from .prompts import build_messages, prompt_hash

litellm.suppress_debug_info = True


@dataclass(frozen=True)
class ModelCallResult:
    model: str
    raw_response: str
    parsed_answer: Any
    confidence: float | None
    format_error: bool
    refusal: bool
    latency_ms: float
    cost_usd: float
    prompt_tokens: int
    completion_tokens: int
    evaluated_at: str


def _encode_image(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    mime = "image/jpeg" if suffix in (".jpg", ".jpeg") else "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return b64, mime


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=3, max=15), reraise=True)
async def _acomplete(
    model_id: str,
    messages: list[dict[str, Any]],
    temperature: float,
    max_tokens: int,
) -> Any:
    return await litellm.acompletion(
        model=model_id,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=45,
    )


async def _call_single_real(
    model_id: str,
    item: dict[str, Any],
    cache: ResponseCache,
    semaphore: asyncio.Semaphore,
    temperature: float = 0.0,
    max_tokens: int = 96,
    variant: int = 0,
    blind: bool = False,
    image_override: Path | None = None,
    data_dir: Path | None = None,
    min_interval_s: float = 0.0,
) -> ModelCallResult:
    raw_img_p = Path(item["image_path"])
    resolved_img = (data_dir / raw_img_p) if (data_dir is not None and not raw_img_p.exists()) else raw_img_p
    img_path = image_override if image_override is not None else resolved_img
    img_sha = "BLIND" if blind else (item.get("image_sha256", "") if image_override is None else f"OVERRIDE:{img_path.name}")
    p_hash = prompt_hash(item["question"], item["answer_type"], variant, blind)
    params = {"temperature": temperature, "max_tokens": max_tokens, "variant": variant, "blind": blind}
    cache_key = cache.make_key(model_id, p_hash, img_sha, params)

    cached = cache.get(cache_key)
    if cached is not None:
        parsed = parse_model_response(cached["raw_response"], item["answer_type"])
        return ModelCallResult(
            model=model_id,
            raw_response=cached["raw_response"],
            parsed_answer=parsed.answer,
            confidence=parsed.confidence,
            format_error=parsed.format_error,
            refusal=parsed.refusal,
            latency_ms=float(cached.get("latency_ms", 0.0)),
            cost_usd=float(cached.get("cost_usd", 0.0)),
            prompt_tokens=int(cached.get("prompt_tokens", 0)),
            completion_tokens=int(cached.get("completion_tokens", 0)),
            evaluated_at=str(cached.get("evaluated_at", "")),
        )

    img_b64: str | None = None
    mime = "image/png"
    if not blind and img_path.exists():
        img_b64, mime = _encode_image(img_path)

    total_latency = 0.0
    total_cost = 0.0
    p_tokens = 0
    c_tokens = 0
    raw_text = ""

    try:
        async with semaphore:
            for attempt in range(2):
                retry_hint = (
                    "Your previous output could not be parsed as valid JSON. "
                    'Reply strictly with {"answer": <value>, "confidence": <0-1>}.'
                    if attempt == 1
                    else None
                )
                messages = build_messages(
                    question=item["question"],
                    answer_type=item["answer_type"],
                    image_b64=img_b64,
                    image_mime=mime,
                    variant=variant,
                    blind=blind,
                    retry_hint=retry_hint,
                )
                t0 = time.perf_counter()
                resp = await _acomplete(model_id, messages, temperature=temperature, max_tokens=max_tokens)
                total_latency += (time.perf_counter() - t0) * 1000.0
                if min_interval_s > 0:
                    await asyncio.sleep(min_interval_s)
                raw_text = (resp.choices[0].message.content or "").strip()
                usage = getattr(resp, "usage", None)
                if usage is not None:
                    p_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
                    c_tokens += int(getattr(usage, "completion_tokens", 0) or 0)
                try:
                    total_cost += float(litellm.completion_cost(completion_response=resp) or 0.0)
                except Exception:
                    pass
                parsed = parse_model_response(raw_text, item["answer_type"])
                if not parsed.format_error or parsed.refusal:
                    break
    except Exception as exc:
        return ModelCallResult(
            model=model_id,
            raw_response=f"API_ERROR: {type(exc).__name__}: {str(exc)[:200]}",
            parsed_answer=None,
            confidence=None,
            format_error=True,
            refusal=False,
            latency_ms=round(total_latency, 2),
            cost_usd=round(total_cost, 6),
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            evaluated_at=datetime.now(UTC).isoformat(),
        )

    parsed = parse_model_response(raw_text, item["answer_type"])
    now_iso = datetime.now(UTC).isoformat()
    cache.set(
        cache_key,
        {
            "raw_response": raw_text,
            "latency_ms": total_latency,
            "cost_usd": total_cost,
            "prompt_tokens": p_tokens,
            "completion_tokens": c_tokens,
            "evaluated_at": now_iso,
        },
    )
    return ModelCallResult(
        model=model_id,
        raw_response=raw_text,
        parsed_answer=parsed.answer,
        confidence=parsed.confidence,
        format_error=parsed.format_error,
        refusal=parsed.refusal,
        latency_ms=round(total_latency, 2),
        cost_usd=round(total_cost, 6),
        prompt_tokens=p_tokens,
        completion_tokens=c_tokens,
        evaluated_at=now_iso,
    )


async def _evaluate_real_async(
    model_id: str,
    items: list[dict[str, Any]],
    cache_dir: Path | None = None,
    max_concurrency: int = 1,
    temperature: float = 0.0,
    max_tokens: int = 96,
    variant: int = 0,
    blind: bool = False,
    image_overrides: dict[str, Path] | None = None,
    data_dir: Path | None = None,
    min_interval_s: float = 0.8,
) -> list[ModelCallResult]:
    cache = ResponseCache(cache_dir)
    semaphore = asyncio.Semaphore(max_concurrency)
    try:
        tasks = [
            _call_single_real(
                model_id=model_id,
                item=item,
                cache=cache,
                semaphore=semaphore,
                temperature=temperature,
                max_tokens=max_tokens,
                variant=variant,
                blind=blind,
                image_override=(image_overrides or {}).get(item["item_id"]),
                data_dir=data_dir,
                min_interval_s=min_interval_s,
            )
            for item in items
        ]
        return await asyncio.gather(*tasks)
    finally:
        cache.close()


def evaluate_items_with_model(
    model_id: str,
    items: list[dict[str, Any]],
    cache_dir: Path | None = None,
    max_concurrency: int = 1,
    temperature: float = 0.0,
    max_tokens: int = 96,
    variant: int = 0,
    blind: bool = False,
    mismatched: bool = False,
    image_overrides: dict[str, Path] | None = None,
    data_dir: Path | None = None,
    min_interval_s: float = 0.8,
) -> list[ModelCallResult]:
    if model_id in {"oracle", "random", "first_option"}:
        mock = MockModel(model_id)
        now_iso = datetime.now(UTC).isoformat()
        results: list[ModelCallResult] = []
        for item in items:
            out = mock.answer(item, blind=blind, mismatched=mismatched)
            parsed = parse_model_response(out["raw_response"], item["answer_type"])
            results.append(
                ModelCallResult(
                    model=model_id,
                    raw_response=out["raw_response"],
                    parsed_answer=parsed.answer,
                    confidence=parsed.confidence,
                    format_error=parsed.format_error,
                    refusal=parsed.refusal,
                    latency_ms=out["latency_ms"],
                    cost_usd=out["cost_usd"],
                    prompt_tokens=0,
                    completion_tokens=0,
                    evaluated_at=now_iso,
                )
            )
        return results

    return asyncio.run(
        _evaluate_real_async(
            model_id=model_id,
            items=items,
            cache_dir=cache_dir,
            max_concurrency=max_concurrency,
            temperature=temperature,
            max_tokens=max_tokens,
            variant=variant,
            blind=blind,
            image_overrides=image_overrides,
            data_dir=data_dir,
            min_interval_s=min_interval_s,
        )
    )
