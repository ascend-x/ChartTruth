# ChartTruth v2 — Verified Chart-Reasoning Stress-Test Factory

Innodata AI Hackathon · **Track 2 (Visual Task Factory)**

ChartTruth generates synthetic business charts from typed specs, independently verifies every gold answer from rendered SVG geometry (with `aria-*` stripped) and clean PNG pixel extents, degrades rasters in controlled tiers, and diagnoses multimodal AI strengths and failure modes with statistical rigor.

![Model Accuracy vs Composite Difficulty](report/fig_accuracy_difficulty.png)

## Pipeline

```text
ChartSpec (stratified) ─► Vega-Lite SVG (normalized) ─► strip aria-*/role ─► SVGVerifier (R²>=0.999, <=0.5%)
       │                                                                            │
       ▼                                                                            ▼
QuestionGenerator + Probes ◄────────────────── DualPathCheck (recompute from measured geometry)
       │                                                                            │
       ▼                                                                            ▼
Clean PNG @2x ─► RasterConsistency (<=1.5px) ─► Degrader (clean/mild/hard, >=6px guard)
       │
       ▼
Evaluate (Mocks + LiteLLM) + Controls (Blind, Mismatched, Paraphrase, Metamorphic)
       │
       ▼
Analyze (DuckDB, Parquet, Cluster Bootstrap CI, Clustered Logit, ECE, Taxonomy) ─► Report (HTML/MD/PNG)
```

## Quickstart (No API Keys Required, ~1 min)

```bash
cd chart-truth
docker compose run --rm charttruth make all-small       # Full offline pipeline with mocks (60 charts, 1,126 items)
docker compose run --rm charttruth make report-cached   # Rebuild report/index.html & FINDINGS.md from committed results
```

Other useful Docker commands:

```bash
docker compose run --rm charttruth make lint test       # ruff, mypy (42 files), pytest (19 tests)
docker compose run --rm charttruth make verify-stats    # 1,400-chart verifier pass-rate audit (200/type)
docker compose run --rm charttruth make repro           # Verify byte-identical SVG and item hashes across runs
```

## Full Run with Model API Keys

```bash
cp .env.example .env   # Set OPENROUTER_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY
docker compose run --rm charttruth python3 -m charttruth.cli evaluate --data data/dev --results results --models "oracle,random,first_option,openrouter/anthropic/claude-haiku-4.5"
docker compose run --rm charttruth make analyze report
```

## Validation Summary

| Check | Result |
|---|---|
| `make verify-stats` (1,400 charts, 7 types) | **99.86%** pass (`bar/hbar/gbar/scatter/sbar=100%`, `line/mline=99.5%`, mean err `0.174%`) |
| Clean raster consistency (`verify/raster.py`) | **<= 0.5 px** max discrepancy |
| Geometric SVG verifier mutants (`30` mutants) | **100%** kill rate (`30/30` rejected) |
| `mutmut` code mutation (`grade.py`) | **82.0%** kill rate (`191/233` killed) |
| `make repro` determinism | **Byte-identical** `svg_bundle_sha256` & `items_sha256` |
| Mock baselines (`dev`, `n=485` main) | `oracle` **100.0%**, `random` **22.5%**, `first_option` **16.7%** |
| Blind control (`n=80`) | `oracle` **17.5%**, `random` **20.0%**, `first_option` **18.8%** |
| Cached real-model probes (OpenRouter) | `claude-haiku-4.5` **86.4%** main (`n=22`, `44/48` overall); `gpt-4o-mini` **75.0%** main (`n=12`, `23/29` overall) |

## Outputs

- `data/dev/` (`items.jsonl`, `manifest.json`, `rejects.jsonl`, `DATASET_CARD.md`, `images/`, `svg/`)
- `samples/` (40 diverse verified sample items + `verification_rejects.jsonl`)
- `schemas/` exported Pydantic JSON Schemas
- `results/` (`results.parquet`, `analysis.json`, `eval_results.jsonl`, `summary.json`, `controls_summary.json`, `EVAL_CARD.md`, `verify_stats.json`)
- `report/` (`index.html`, `FINDINGS.md`, `fig_*.png`)
- `docs/` (`TECHNICAL_EXPLANATION.md`, `VALIDATION.md`, `DECISIONS.md`, `MANUAL_FIXES.md`, `DEMO_SCRIPT.md`)

## Declared Models & Tools

- **Models:** `oracle`, `random`, `first_option` (offline mocks); `openrouter/anthropic/claude-haiku-4.5` and `openrouter/openai/gpt-4o-mini` (evaluated 2026-12-06 via OpenRouter/LiteLLM until account credits exhausted).
- **Libraries:** `pydantic`, `typer`, `vl-convert-python`, `lxml`, `pillow`, `numpy`, `opencv-python-headless`, `pyyaml`, `litellm`, `tenacity`, `diskcache`, `pandas`, `pyarrow`, `duckdb`, `scipy`, `statsmodels`, `matplotlib`, `jinja2`, `pytest`, `hypothesis`, `mutmut`, `ruff`, `mypy`.
- **Coding Agent:** Built with Antigravity AI coding assistant.

## Limitations

- Charts are synthetic Vega-Lite plots across 7 chart types (`bar`, `hbar`, `gbar`, `line`, `scatter`, `sbar`, `mline`) and English templates.
- Real multimodal model sample sizes (`n=48`, `n=29`) were bounded by OpenRouter credit limits; full `test` split evaluation (`make data eval`) requires funded API credentials.
