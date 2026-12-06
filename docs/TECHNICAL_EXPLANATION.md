# Technical Explanation — ChartTruth v2

## 1. Problem Statement & Practical Impact
Analysts, business teams, and automated workflows increasingly rely on multimodal AI models to extract numbers, compare categories, and check visual integrity in charts. A silent misread (for instance, ignoring a truncated y-axis or rounding a bar to the nearest gridline) directly causes flawed decisions. ChartTruth generates **verified, controllable, reproducible** chart-reasoning tasks and diagnoses **where each model succeeds and where it fails**.

## 2. Design Decisions
- **Spec-first (`spec.py`):** Typed Pydantic v2 schemas (`ChartSpec`, `QuestionItem`, `EvalResult`, `VerifierReport`) serve as the single source of truth; JSON schemas are exported to `schemas/`.
- **Vega-Lite via `vl-convert-python` (`render/vegalite.py`):** Declarative chart specs render deterministically to SVG and `@2x` PNG without a headless browser, while producing clean class-tagged SVG geometry (`role-axis`, `mark-rect`, `mark-symbol`, `mark-line`, `role-legend`).
- **Dual-path ground truth (`verify/`):** Gold answers are computed from `ChartSpec`, while an independent verifier strips all `aria-*` and `role` attributes (`strip_semantics`), calibrates axes from tick/label geometry (`R² >= 0.999`), recovers mark values, checks `max|measured - spec| / axis_range <= 0.5%`, and recomputes every question's answer from measured geometry.
- **Raster consistency (`verify/raster.py`):** On clean `@2x` PNGs for `bar`/`hbar`/`gbar` (distinct palettes), OpenCV connected-component pixel boxes are compared against plot-clipped SVG mark rects (`<= 1.5 px` gate, `<= 0.5 px` observed).
- **Degrade-after-verify (`render/degrade.py`):** Raster degradations (`clean`, `mild`, `hard`) are applied only after verification, never re-verified, and protected by a `>= 6 px` smallest-label legibility guard.

## 3. Core Assumptions
- Data is purely synthetic across 11 realistic domain contexts (`config/contexts.yaml`).
- Questions have single deterministic answers (`number`, `category`, `category_list`, `bool`, `count`) with tick-resolution-aware tolerances and a 50% relative-tolerance skip guard.

## 4. Reused Components & Libraries
- **Rendering & Raster:** `vl-convert-python`, `Pillow`, `numpy`, `opencv-python-headless`, `lxml`
- **Schemas, CLI, Config:** `pydantic` v2, `typer`, `pyyaml`
- **Evaluation & Cache:** `litellm`, `tenacity`, `diskcache`
- **Analytics & Reporting:** `pandas`, `pyarrow`, `duckdb`, `scipy`, `statsmodels`, `matplotlib`, `jinja2`
- **Quality & Testing:** `pytest`, `hypothesis`, `mutmut`, `ruff`, `mypy`

## 5. Declared Models & Tools
- **Mock Baselines:** `oracle`, `random`, `first_option` (executed on all 60 `dev` charts / 1,126 items + 80 blind + 80 mismatched + 40 paraphrase controls).
- **Real Multimodal Models (via OpenRouter / LiteLLM, evaluated 2026-12-06):**
  - `openrouter/anthropic/claude-haiku-4.5` (`temperature=0.0`, `n=48` cached items before OpenRouter credits exhausted: `44/48 = 91.7%` overall, `19/22 = 86.4%` main)
  - `openrouter/openai/gpt-4o-mini` (`temperature=0.0`, `n=29` cached items before OpenRouter credits exhausted: `23/29 = 79.3%` overall, `9/12 = 75.0%` main)
- **Coding Agent Declaration:** Built with assistance from Antigravity AI coding assistant.

## 6. Task Variation Strategy
- **7 Chart Types:** `bar`, `hbar`, `gbar`, `line`, `scatter`, `sbar`, `mline`.
- **11 Question Types (each with >=3 paraphrase templates):** `READ`, `EXTREMUM`, `COMPARE`, `COMPUTE_DIFF`, `COUNT_THRESH`, `INTEGRITY_TRUNC`, `LEGEND_LOOKUP`, `COMPUTE_RATIO`, `TREND_MAXJUMP`, `RANK_TOPK`, `INTEGRITY_LOG`.
- **9 Stratified Difficulty Axes:** `n_items`, `min_gap`, `axis` (`linear_zero`, `truncated`, `log`), `gridlines`, `data_labels`, `label_rotation`, `legend_similarity`, `distractors`, `raster_tier`, with near-duplicate rejection.
- **Decomposition & Metamorphic Variants:** Operand `READ_PROBE` items share `group_id` / `parent_item_id` to separate `PERCEPTION_ERROR` from `ARITHMETIC_ERROR`; metamorphic transforms (`REORDER`, `RECOLOR`, `FONT_RESIZE`, `SWAP_ORIENTATION`, `SCALE_VALUES`) are re-verified through the SVG verifier.

## 7. Difficulty Modeling & Statistics
- Composite heuristic difficulty `D` is complemented by clustered logistic regression (`statsmodels` GLM Binomial with `spec_id`-clustered SEs) and `spec_id`-clustered bootstrap 95% CIs (`analyze.py`).

## 8. Verification & Pitfalls Resolved
1. **Aria-label circularity:** Vega-Lite writes `category` and `value` into `aria-label`; stripped unconditionally prior to parsing.
2. **Clip-path non-determinism:** Process-global `clipN` IDs normalized per SVG document (`normalize_svg_ids`), verified by `make repro`.
3. **Tick-line integer rounding:** Slope fitted from floating-point label coordinates; intercept calibrated from tick lines (`~0.174%` mean residual error across 1,400 charts).
4. **Legend nesting & truncated-bar clipping:** Fixed `role-scope` legend pairing and plot-frame bbox clipping for truncated bars in `verify/bar.py` and `verify/raster.py`.

## 9. Limitations
- Synthetic charts and English templates only; `pie`/`donut` and `INTEGRITY_MISLEAD` remain future extensions.
- Real multimodal model runs were capped by OpenRouter account credit exhaustion (`n=48` / `n=29`), so full-scale real-model `test` evaluation requires funded API credits (`make data eval controls analyze report`).
