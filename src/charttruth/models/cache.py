from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import diskcache


class ResponseCache:
    def __init__(self, cache_dir: Path | None = None) -> None:
        target = cache_dir or Path(".cache/llm_responses")
        target.mkdir(parents=True, exist_ok=True)
        self._cache = diskcache.Cache(str(target))

    @staticmethod
    def make_key(
        model_id: str,
        prompt_hash_str: str,
        image_sha256: str,
        params: dict[str, Any],
    ) -> str:
        raw = json.dumps(
            {
                "model_id": model_id,
                "prompt_hash": prompt_hash_str,
                "image_sha256": image_sha256,
                "params": params,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        val = self._cache.get(key)
        return val if isinstance(val, dict) else None

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._cache.set(key, value)

    def close(self) -> None:
        self._cache.close()
