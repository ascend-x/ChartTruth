from __future__ import annotations

import json
import random
from typing import Any


class MockModel:
    def __init__(self, name: str) -> None:
        self.name = name

    def answer(self, item: dict[str, Any], blind: bool = False, mismatched: bool = False) -> dict[str, Any]:
        ans_type = item["answer_type"]
        cats = list(item.get("categories") or ["A", "B", "C", "D"])
        rng = random.Random(f"{self.name}:{item['item_id']}:{blind}:{mismatched}")

        if self.name == "oracle":
            if blind or mismatched:
                # An image-aware oracle cannot see the answer when blind or mismatched -> random guess
                ans = self._random_guess(rng, ans_type, cats)
                conf = 0.25
            else:
                ans = item["gold"]
                conf = 1.0
        elif self.name == "random":
            ans = self._random_guess(rng, ans_type, cats)
            conf = 0.5
        elif self.name == "first_option":
            if ans_type == "bool":
                ans = True
            elif ans_type == "count":
                ans = 1
            elif ans_type == "number":
                ans = 50.0
            elif ans_type == "category_list":
                ans = cats[:3]
            else:
                ans = cats[0]
            conf = 0.5
        else:
            raise ValueError(f"Unknown mock model: {self.name}")

        raw = json.dumps({"answer": ans, "confidence": conf})
        return {
            "raw_response": raw,
            "answer": ans,
            "confidence": conf,
            "latency_ms": 0.1,
            "cost_usd": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
        }

    @staticmethod
    def _random_guess(rng: random.Random, ans_type: str, cats: list[str]) -> Any:
        if ans_type == "bool":
            return rng.choice([True, False])
        if ans_type == "number":
            return round(rng.uniform(5.0, 200.0), 1)
        if ans_type == "count":
            return rng.randint(0, max(len(cats), 1))
        if ans_type == "category_list":
            k = min(3, len(cats))
            return rng.sample(cats, k=k)
        return rng.choice(cats)
