from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.DOTALL)
_NUM_RE = re.compile(r"^\s*[$€£¥]?\s*([+-−]?\d[\d,]*(?:\.\d+)?)\s*([kKmMbB%])?\s*\.?\s*$")
_REFUSAL_RE = re.compile(
    r"\b(cannot|can't|unable to|impossible to|not visible|no image|don't have|do not have|cannot determine|unclear)\b",
    re.IGNORECASE,
)

_TRUE_STRINGS = {"true", "yes", "y", "does", "1", "correct", "faithful"}
_FALSE_STRINGS = {"false", "no", "n", "doesn't", "does not", "0", "incorrect", "not faithful"}


@dataclass(frozen=True)
class ParsedResponse:
    answer: Any
    confidence: float | None
    format_error: bool
    refusal: bool


def parse_number_token(val: Any) -> float | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if not isinstance(val, str):
        return None
    text = val.strip().replace("−", "-")
    match = _NUM_RE.match(text)
    if not match:
        # Try extracting first number if trailing units like "12.5 ms" or "45 USD M"
        loose = re.search(r"([+-]?\d[\d,]*(?:\.\d+)?)\s*([kKmMbB%])?", text)
        if not loose:
            return None
        num_str, suffix = loose.group(1), loose.group(2)
    else:
        num_str, suffix = match.group(1), match.group(2)
    try:
        num = float(num_str.replace(",", ""))
    except ValueError:
        return None
    if suffix:
        s = suffix.lower()
        if s == "k":
            num *= 1_000.0
        elif s == "m":
            num *= 1_000_000.0
        elif s == "b":
            num *= 1_000_000_000.0
    return num


def parse_bool_token(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)) and val in (0, 1):
        return bool(val)
    if not isinstance(val, str):
        return None
    cleaned = val.strip().lower().strip(".!?,;:\"'")
    if cleaned in _TRUE_STRINGS:
        return True
    if cleaned in _FALSE_STRINGS:
        return False
    if cleaned.startswith("yes"):
        return True
    if cleaned.startswith("no"):
        return False
    return None


def _coerce_by_type(raw_ans: Any, answer_type: str) -> tuple[Any, bool]:
    if raw_ans is None:
        return None, True
    if answer_type == "number":
        num = parse_number_token(raw_ans)
        return (num, num is None)
    if answer_type == "count":
        num = parse_number_token(raw_ans)
        if num is None or abs(num - round(num)) > 1e-6:
            return None, True
        return int(round(num)), False
    if answer_type == "bool":
        b = parse_bool_token(raw_ans)
        return (b, b is None)
    if answer_type == "category":
        if isinstance(raw_ans, (list, dict)):
            return None, True
        text = str(raw_ans).strip().strip(".\"'")
        return (text, len(text) == 0)
    if answer_type == "category_list":
        if isinstance(raw_ans, list):
            items = [str(x).strip().strip(".\"'") for x in raw_ans if str(x).strip()]
            return (items, len(items) == 0)
        if isinstance(raw_ans, str):
            items = [p.strip().strip(".\"'") for p in re.split(r"[,;\n]+", raw_ans) if p.strip()]
            return (items, len(items) == 0)
        return None, True
    return raw_ans, False


def parse_model_response(raw: str, answer_type: str) -> ParsedResponse:
    text = (raw or "").strip()
    if not text:
        return ParsedResponse(answer=None, confidence=None, format_error=True, refusal=False)

    # Check fenced JSON first, then raw JSON object
    candidate_json: str | None = None
    fence = _FENCE_RE.search(text)
    if fence:
        candidate_json = fence.group(1).strip()
    elif text.startswith("{") and text.endswith("}"):
        candidate_json = text
    else:
        obj = _JSON_OBJ_RE.search(text)
        if obj:
            candidate_json = obj.group(0)

    if candidate_json is not None:
        try:
            payload = json.loads(candidate_json)
            if isinstance(payload, dict) and "answer" in payload:
                raw_ans = payload.get("answer")
                conf_raw = payload.get("confidence")
                conf: float | None = None
                if isinstance(conf_raw, (int, float)) and not isinstance(conf_raw, bool):
                    conf = max(0.0, min(1.0, float(conf_raw)))
                if isinstance(raw_ans, str) and _REFUSAL_RE.search(raw_ans):
                    return ParsedResponse(answer=None, confidence=conf, format_error=False, refusal=True)
                coerced, err = _coerce_by_type(raw_ans, answer_type)
                return ParsedResponse(answer=coerced, confidence=conf, format_error=err, refusal=False)
        except json.JSONDecodeError:
            pass

    if _REFUSAL_RE.search(text):
        return ParsedResponse(answer=None, confidence=None, format_error=True, refusal=True)

    # Fallback: try coercing plain text response, but flag format_error=True since JSON contract was broken
    coerced, _ = _coerce_by_type(text, answer_type)
    return ParsedResponse(answer=coerced, confidence=None, format_error=True, refusal=False)
