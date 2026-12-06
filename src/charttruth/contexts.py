from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class ContextDomain:
    id: str
    title: str
    x_title: str
    y_title: str
    unit: str
    number_format: str
    value_range: tuple[float, float]
    categories: tuple[str, ...]


DEFAULT_CONTEXTS_PATH = Path(__file__).resolve().parents[2] / "config" / "contexts.yaml"


def load_contexts(path: Path | None = None) -> list[ContextDomain]:
    cfg_path = path or DEFAULT_CONTEXTS_PATH
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    contexts: list[ContextDomain] = []
    for entry in data.get("contexts", []):
        lo, hi = entry["value_range"]
        contexts.append(
            ContextDomain(
                id=entry["id"],
                title=entry["title"],
                x_title=entry["x_title"],
                y_title=entry["y_title"],
                unit=entry["unit"],
                number_format=entry["number_format"],
                value_range=(float(lo), float(hi)),
                categories=tuple(entry["categories"]),
            )
        )
    if len(contexts) < 10:
        raise ValueError(f"Expected >=10 contexts, got {len(contexts)}")
    return contexts
