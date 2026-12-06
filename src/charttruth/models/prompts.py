from __future__ import annotations

import hashlib
import json
from typing import Any

SYSTEM_VARIANTS: tuple[str, ...] = (
    (
        "You are given a chart image and a question. Reply ONLY with valid JSON: "
        '{"answer": <value>, "confidence": <0-1>}. Do not include extra text.'
    ),
    (
        "Inspect the chart image and answer the question accurately. Output strictly a single JSON "
        'object matching {"answer": <value>, "confidence": <number between 0 and 1>}.'
    ),
    (
        "Analyze the provided chart to answer the question. Return ONLY a JSON object with keys "
        '"answer" and "confidence" (from 0 to 1), with no surrounding prose.'
    ),
)

BLIND_SYSTEM_PROMPT = (
    "No image is available; give your best guess based on the question alone. "
    'Reply ONLY with valid JSON: {"answer": <value>, "confidence": <0-1>}.'
)

FORMAT_HINTS: dict[str, str] = {
    "number": "Answer format: a single numeric value (no units or symbols).",
    "count": "Answer format: a single integer.",
    "bool": "Answer format: boolean true or false.",
    "category": "Answer format: exact category label string as shown on the chart.",
    "category_list": "Answer format: JSON array of exact category label strings in the requested order.",
}


def build_messages(
    question: str,
    answer_type: str,
    image_b64: str | None = None,
    image_mime: str = "image/png",
    variant: int = 0,
    blind: bool = False,
    retry_hint: str | None = None,
) -> list[dict[str, Any]]:
    sys_text = BLIND_SYSTEM_PROMPT if blind else SYSTEM_VARIANTS[variant % len(SYSTEM_VARIANTS)]
    hint = FORMAT_HINTS.get(answer_type, "")
    user_text = f"{question}\n{hint}".strip()
    if retry_hint:
        user_text = f"{user_text}\n{retry_hint}"

    if blind or image_b64 is None:
        user_content: Any = user_text
    else:
        user_content = [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{image_b64}"}},
        ]

    return [
        {"role": "system", "content": sys_text},
        {"role": "user", "content": user_content},
    ]


def prompt_hash(question: str, answer_type: str, variant: int, blind: bool) -> str:
    payload = json.dumps(
        {"q": question, "t": answer_type, "v": variant, "b": blind},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
