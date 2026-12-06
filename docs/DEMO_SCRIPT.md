# ChartTruth v2 — Walkthrough Demo Script (4–5 min)

| Time | Command / View | Narrative |
|---|---|---|
| 0:00–0:25 | Open `report/index.html` hero figure | Wrong chart reads in dashboards/reports become silent wrong decisions. ChartTruth generates verified chart stress-tests and diagnoses where models succeed or fail. |
| 0:25–1:10 | `docker compose run --rm charttruth python3 -m charttruth.cli generate --split dev --out data/dev --count 60` + open 3 images (`clean`, `mild`, `hard`) | Stratified sampling across 7 chart types, 9 difficulty axes (near-equal gaps, truncated/log axes, label rotation, similar-hue legends, distractors, raster degradation). |
| 1:10–2:10 | `docker compose run --rm charttruth pytest tests/test_verifier_and_mutants.py -v` + `verify-stats` output | Independent SVG geometry verifier strips `aria-*`/`role`, calibrates axes (`R² >= 0.999`), checks clean raster pixels (`<= 0.5 px`), and kills 100% of geometric mutants. |
| 2:10–2:50 | Show `results/EVAL_CARD.md` and `fig_controls.png` | Cached evaluation of real models (`claude-haiku-4.5`, `gpt-4o-mini`) + `oracle`/`random`/`first_option`, plus blind & mismatched-image necessity controls. |
| 2:50–3:50 | Walk through `report/index.html` & `report/FINDINGS.md` | Strengths (>=90% slices), perception-vs-reasoning decomposition gap, truncated-axis failures, calibration ECE, and failure gallery. |
| 3:50–4:30 | `docker compose run --rm charttruth make lint test repro report-cached` | Byte-identical reproducibility (`make repro`), `ruff`+`mypy`+`pytest`, `mutmut` mutation testing, and offline judge rerun (`make all-small`). |
| 4:30–4:50 | Limitations & next steps | Synthetic charts, covered types, adaptive frontier search (`charttruth frontier`), and future chart types (`pie`/`dual-axis`). |
