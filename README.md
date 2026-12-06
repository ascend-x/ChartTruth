# ChartTruth — Verified Chart-Reasoning Stress-Test Factory

**Innodata AI Hackathon · Track 2 (Visual Task Factory)**

> **Problem:** Analysts, dashboards, and automated pipelines increasingly ask multimodal AI models to read charts and answer quantitative or integrity questions. A single misread bar, ignored truncated axis, or gridline-rounding error silently becomes a wrong decision. **ChartTruth** automatically generates synthetic chart tasks, verifies every ground-truth answer twice from independent visual geometry, and diagnoses *where and why* multimodal AI models succeed or fail.

![Model Accuracy vs Composite Difficulty](report/fig_accuracy_difficulty.png)

---

## End-to-End Plan & Pipeline Stages

ChartTruth executes a deterministic five-stage factory plan where every generated task is independently verified before evaluation and every reported metric is computed from saved artifacts:

| Stage | Module(s) | What Happens | Acceptance Gate |
|---|---|---|---|
| **1. Spec & Stratified Sampling** | `spec.py`, `contexts.py`, `sampler.py` | Sample typed `ChartSpec` instances across 11 domain contexts, 7 chart types, and 9 difficulty axes with near-duplicate filtering. | Balanced strata coverage; Pydantic schema validation. |
| **2. Render & Dual-Path Verification** | `render/vegalite.py`, `verify/` | Render normalized Vega-Lite SVG (`normalize_svg_ids`), strip `aria-*`/`role` attributes, calibrate axes (`R² >= 0.999`), recover mark values from SVG geometry, and check clean `@2x` PNG pixel extents (`verify/raster.py`). | SVG residual `<= 0.5%`; raster bbox error `<= 1.5 px`; `>= 95%` mutant kill rate. |
| **3. Questions, Probes & Variants** | `questions/`, `probes.py`, `metamorphic.py` | Generate 11 question types (`>= 3` paraphrases each), recompute answers from measured SVG geometry, emit `READ_PROBE` operand checks, and render re-verified metamorphic variants. | Dual-path gold agreement; tick-resolution tolerance `<= 50%`. |
| **4. Controlled Degradation & Evaluation** | `render/degrade.py`, `models/`, `controls.py` | Degrade clean rasters (`clean` / `mild` / `hard`) with a `>= 6 px` label-legibility guard; evaluate mocks + LiteLLM models plus blind, mismatched-image, and paraphrase controls. | `oracle = 100%`; `random` / `blind` near chance; cached JSON-only calls. |
| **5. Statistical Analysis & Reporting** | `parse.py`, `grade.py`, `taxonomy.py`, `analyze.py`, `report.py` | Grade responses, tag failure modes, compute `spec_id`-clustered bootstrap 95% CIs, clustered logit difficulty, ECE calibration, and emit static HTML/Markdown reports. | Zero hand-typed numbers; rebuildable via `make report-cached`. |

### Visual Architecture

```mermaid
flowchart TD
    classDef stage fill:#eff6ff,stroke:#2563eb,stroke-width:1.5px,color:#0f172a
    classDef gate fill:#fef3c7,stroke:#d97706,stroke-width:1.5px,color:#78350f
    classDef reject fill:#fee2e2,stroke:#dc2626,stroke-width:1.5px,color:#7f1d1d
    classDef out fill:#dcfce7,stroke:#16a34a,stroke-width:1.5px,color:#14532d

    subgraph S1["1. Spec & Stratified Sampling"]
        CFG["config/dataset.yaml + contexts.yaml"] --> SMP["Stratified Sampler (7 types x 9 axes)"]
        SMP --> SPEC["Typed ChartSpec (Pydantic v2)"]
    end

    subgraph S2["2. Render & Dual-Path Verification"]
        SPEC --> VL["Vega-Lite Renderer (vl-convert-python)"]
        VL --> NORM["Normalized SVG (clip IDs normalized)"]
        NORM --> STRIP["Strip aria-* & role Attributes"]
        STRIP --> SVGV["SVG Geometry Verifier (R2 >= 0.999, err <= 0.5%)"]
        NORM --> PNG["Clean PNG @2x"]
        PNG --> RAST["Raster Consistency (OpenCV <= 1.5 px)"]
    end

    subgraph S3["3. Questions, Probes & Variants"]
        SPEC --> QGEN["Question Generator (11 types x 3 paraphrases)"]
        SVGV --> DUAL{"Dual-Path Agreement?"}
        QGEN --> DUAL
        DUAL -->|Mismatch| REJ["rejects.jsonl (Logged Audit Trail)"]
        SVGV -->|Fail| REJ
        RAST -->|Fail| REJ
        DUAL -->|Match| PROBE["READ_PROBE Operands & Metamorphic Variants"]
        RAST -->|Pass| DEG["Degrader (clean / mild / hard, >= 6 px guard)"]
        PROBE --> DATA["Verified Dataset (items.jsonl + manifest.json)"]
        DEG --> DATA
    end

    subgraph S4["4. Evaluation & Controls"]
        DATA --> RUN["Model Runner (LiteLLM + diskcache + Mocks)"]
        DATA --> CTRL["Controls (Blind, Mismatched Image, Paraphrase)"]
        RUN --> PARSE["Parser + Deterministic Graders + Taxonomy"]
        CTRL --> PARSE
    end

    subgraph S5["5. Analytics & Reporting"]
        PARSE --> ANALYZE["Analyzer (DuckDB, Parquet, Cluster Bootstrap, Logit, ECE)"]
        ANALYZE --> REP["Static Report (index.html, FINDINGS.md, EVAL_CARD.md, PNGs)"]
    end

    class CFG,SMP,SPEC,VL,NORM,STRIP,SVGV,PNG,RAST,QGEN,PROBE,DEG,RUN,CTRL,PARSE,ANALYZE stage
    class DUAL gate
    class REJ reject
    class DATA,REP out
```

---

## Task Variation Matrix

- **7 Chart Types:** `bar`, `hbar`, `gbar` (grouped), `line`, `scatter`, `sbar` (stacked), `mline` (multi-line).
- **11 Question Types (`>= 3` templates each):**
  - *Core & Lookup:* `READ`, `EXTREMUM`, `COMPARE`, `LEGEND_LOOKUP`
  - *Quantitative Reasoning:* `COMPUTE_DIFF`, `COMPUTE_RATIO`, `COUNT_THRESH`, `TREND_MAXJUMP`, `RANK_TOPK`
  - *Chart Integrity:* `INTEGRITY_TRUNC` (non-zero baseline), `INTEGRITY_LOG` (logarithmic axis detection)
- **9 Stratified Difficulty Axes:** `n_items`, `min_gap`, `axis` (`linear_zero` / `truncated` / `log`), `gridlines`, `data_labels`, `label_rotation` (`0°` / `45°` / `90°`), `legend_similarity` (`distinct` / `similar` / `near_gray`), `distractors` (`0` / `1` / `3`), and `raster_tier` (`clean` / `mild` / `hard`).
- **Diagnostic Probes & Controls:**
  - *Decomposition Probes (`READ_PROBE`):* Separates `PERCEPTION_ERROR` (misread operand) from `ARITHMETIC_ERROR` (operands read right, computation wrong).
  - *Metamorphic Variants:* `REORDER`, `RECOLOR`, `FONT_RESIZE`, `SWAP_ORIENTATION`, `SCALE_VALUES`.
  - *Image-Necessity & Prompt Controls:* Blind (no image), Mismatched Image (different chart), and 3 System Prompt Paraphrases.

---

## Quickstart

### 1. Judge / Offline Verification (No API Keys Required, ~1 min)

```bash
git clone https://github.com/ascend-x/ChartTruth.git
cd ChartTruth

# Full offline end-to-end pipeline with mock baselines (60 charts, 1,126 items)
docker compose run --rm charttruth make all-small

# Rebuild report/index.html, report/FINDINGS.md, and results/EVAL_CARD.md from committed results
docker compose run --rm charttruth make report-cached
```

### 2. Verification, Quality & Reproducibility Checks

```bash
docker compose run --rm charttruth make lint test       # ruff, mypy (42 source files), pytest (19 tests)
docker compose run --rm charttruth make verify-stats    # 1,400-chart verifier agreement audit (200/type)
docker compose run --rm charttruth make repro           # Byte-identical SVG & item hashes across two runs
docker compose run --rm charttruth python3 -m charttruth.cli frontier --model oracle --steps 3
```

### 3. Running with Real Multimodal Model APIs

```bash
cp .env.example .env   # Add OPENROUTER_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY
docker compose run --rm charttruth python3 -m charttruth.cli evaluate \
  --data data/dev --results results \
  --models "oracle,random,first_option,openrouter/anthropic/claude-haiku-4.5,openrouter/openai/gpt-4o-mini"
docker compose run --rm charttruth make controls analyze report
```

---

## Validation Evidence & Observed Findings

### Verification & Test Integrity

| Check | Scope | Observed Result |
|---|---|---|
| `make verify-stats` | 1,400 synthetic charts (200/type across 7 types) | **99.86%** pass (`bar/hbar/gbar/scatter/sbar = 100%`, `line/mline = 99.5%`, mean SVG error `0.174%`, max `0.439%`) |
| Clean raster consistency | `verify/raster.py` (`@2x` PNG vs clipped SVG rects) | **<= 0.5 px** max discrepancy (`<= 1.5 px` gate) |
| SVG verifier mutants | 30 structural mutants (`test_verifier_and_mutants.py`) | **100%** kill rate (`30/30` rejected) |
| Code mutation (`mutmut`) | `src/charttruth/grade.py` (`test_parser_grader.py`) | **82.0%** kill rate (`191/233` killed) |
| Determinism (`make repro`) | Two independent runs (`count=30`) | **Byte-identical** `svg_bundle_sha256` & `items_sha256` |
| Static analysis & tests | `make lint test` inside Docker | `ruff` 0 errors, `mypy` 0 errors (42 files), `19/19` pytest passing |

### Model Evaluation Summary

| Model | Scope | Main Accuracy (95% Cluster CI) | Overall / Controls / Key Diagnostic |
|---|---|---|---|
| `oracle` (mock) | `dev` (`n=485` main, `1,126` total) | **100.0%** `[100.0%, 100.0%]` | Blind `17.5%` (`n=80`), Mismatched `18.8%` (`n=80`), Metamorphic `100.0%` |
| `random` (mock) | `dev` (`n=485` main, `1,126` total) | **22.5%** `[19.8%, 25.7%]` | Blind `20.0%` (`n=80`), ECE `0.2753` |
| `first_option` (mock) | `dev` (`n=485` main, `1,126` total) | **16.7%** `[13.9%, 19.4%]` | Blind `18.8%` (`n=80`), ECE `0.3330` |
| `openrouter/anthropic/claude-haiku-4.5` | Cached live probe (`n=22` main, `48` total) | **86.4%** `[55.5%, 97.0%]` | `44/48` (`91.7%`) overall; `100%` on `linear_zero` (`n=15`); missed `gbar` `COMPUTE_DIFF` and emitted prose `FORMAT_ERROR` on `TREND_MAXJUMP` |
| `openrouter/openai/gpt-4o-mini` | Cached live probe (`n=12` main, `29` total) | **75.0%** `[75.0%, 75.0%]` | `23/29` (`79.3%`) overall; decomposition probes caught gridline-rounding `PERCEPTION_ERROR` (`85.3 -> 100.0`) driving downstream `COMPUTE_DIFF`/`COMPUTE_RATIO` failures |

---

## Repository Map

```text
ChartTruth/
├── config/
│   ├── contexts.yaml          # 11 realistic chart domains, units, and value ranges
│   ├── dataset.yaml           # Split seeds, chart types, tolerances, control limits
│   └── models.yaml            # Mock baselines and LiteLLM model definitions
├── src/charttruth/
│   ├── spec.py                # Pydantic v2 schemas & JSON Schema exporter
│   ├── sampler.py             # Stratified multi-axis sampler & near-duplicate filter
│   ├── render/                # Vega-Lite SVG, clip-id normalization, @2x PNG, degradation
│   ├── verify/                # aria-* stripping, axis calibration, geometry & raster checks
│   ├── questions/             # 11 question generators with paraphrases & dual-path check
│   ├── probes.py              # Decomposition operand probes & perception-reasoning gap
│   ├── metamorphic.py         # 5 metamorphic chart transforms & consistency scoring
│   ├── controls.py            # Blind, mismatched-image, and prompt-paraphrase controls
│   ├── models/                # LiteLLM async client, diskcache, prompts, mock models
│   ├── parse.py / grade.py    # Unit/JSON parser, deterministic graders, LCS partial score
│   ├── taxonomy.py            # Automatic failure-mode classifier
│   ├── analyze.py / report.py # DuckDB, Parquet, cluster bootstrap, logit, ECE, HTML/MD
│   └── cli.py                 # Typer CLI entrypoints
├── tests/                     # Unit, Hypothesis property, verifier mutant, & E2E tests
├── data/dev/                  # Verified dev dataset, manifest, rejects, & DATASET_CARD.md
├── samples/                   # 40 diverse inspectable samples + verification_rejects.jsonl
├── schemas/                   # Exported JSON Schemas
├── results/                   # Parquet, analysis.json, EVAL_CARD.md, verify_stats.json
├── report/                    # Offline report/index.html, FINDINGS.md, & diagnostic PNGs
├── docs/                      # TECHNICAL_EXPLANATION, VALIDATION, DECISIONS, MANUAL_FIXES, DEMO_SCRIPT
├── Dockerfile / docker-compose.yml / Makefile
└── .github/workflows/ci.yml
```

---

## Declared Models, Tools & Limitations

- **Evaluated Models:** `oracle`, `random`, `first_option` (offline mocks); `openrouter/anthropic/claude-haiku-4.5` and `openrouter/openai/gpt-4o-mini` (evaluated 2026-12-06 via OpenRouter/LiteLLM until account credits exhausted).
- **Core Stack:** `pydantic`, `typer`, `vl-convert-python`, `lxml`, `pillow`, `numpy`, `opencv-python-headless`, `pyyaml`, `litellm`, `tenacity`, `diskcache`, `pandas`, `pyarrow`, `duckdb`, `scipy`, `statsmodels`, `matplotlib`, `jinja2`, `pytest`, `hypothesis`, `mutmut`, `ruff`, `mypy`.
- **Coding Agent Declaration:** Built with assistance from the Antigravity AI coding assistant.
- **Limitations:** Charts are synthetic Vega-Lite plots across 7 chart types and English templates (`pie`/`donut` and `INTEGRITY_MISLEAD` are deferred extensions). Real multimodal sample sizes (`n=48`, `n=29`) were bounded by OpenRouter credit limits; full `test`-split runs require funded API keys.
