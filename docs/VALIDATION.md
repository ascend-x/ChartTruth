# Validation Evidence — ChartTruth v2

All checks below were executed inside the `chart-truth-charttruth` Docker container (`python:3.12-slim`) and are reproducible via `Makefile` targets.

| # | Evidence | Method | Observed Result | Target |
|---|---|---|---|---|
| V1 | Verifier agreement | `make verify-stats` (`n=200` per type, `1,400` total across 7 types) | **99.86%** (`1398/1400`: `bar/hbar/gbar/scatter/sbar=100%`, `line/mline=99.5%`; mean err `0.174%`, max err `0.439%`; 2 rejects logged at `0.532%` and `0.525%`) | >=99% pass |
| V2 | Verifier mutation kill rate | `tests/test_verifier_and_mutants.py` (`30` structural SVG/spec mutants: wrong tick label, swapped category labels, deleted bar, stretched bar, altered spec, shifted Y-axis) | **100%** (`30/30` rejected) | >=95% rejected |
| V3 | Code mutation testing | `mutmut run` on `src/charttruth/grade.py` against `tests/test_parser_grader.py` | **82.0%** (`191/233` killed, `42` survived, `175.14 mutations/s`) | Reported + survivors logged |
| V4 | Raster consistency | Clean `@2x` PNG OpenCV connected-component bboxes vs clipped SVG rects (`verify/raster.py`) | **100%** (`<= 0.5 px` max error across all verified bar/hbar/gbar charts) | <=1.5 px for >=99% |
| V5 | Oracle model | `oracle` mock through full `dev` pipeline (`n=485` main, `1,126` total) | **100.0%** | Exactly 100% |
| V6 | Floor baselines | `random` and `first_option` mocks on `dev` (`n=485` main) | `random` **22.5%** `[19.8%, 25.7%]`; `first_option` **16.7%** `[13.9%, 19.4%]` | Near chance |
| V7 | Blind control | No-image runs (`n=80`) | `oracle` **17.5%**, `random` **20.0%**, `first_option` **18.8%** | Near chance |
| V8 | Mismatched-image control | Different-chart image paired with question (`n=80`) | `oracle` **18.8%**, `random` **22.5%**, `first_option` **18.8%** | Reveals image dependence |
| V9 | Determinism | `make repro` (2 independent generations, `count=30`) | **Identical** (`svg_bundle_sha256` = `2c350167...`, `items_sha256` = `5403c72c...`) | Identical |
| V10 | Tolerance sanity | Tick-aware `READ` / `COMPUTE_DIFF` tolerances + 50% relative cap guard (`questions/base.py`) | Enforced in code; sub-tick/unresolvable items skipped | No sub-tick ambiguity |
| V11 | Parser & grader tests | Table-driven + Hypothesis property tests (`tests/test_parser_grader.py`) | **19/19** pytest tests pass | All pass |
| V12 | Static checks | `make lint` (`ruff check src tests` + `mypy src`) | **0 errors** (`42` source files type-checked) | Clean |
| V13 | Live real-model probe | OpenRouter cached evaluations (`openrouter/anthropic/claude-haiku-4.5` `n=48` total / `22` main; `openrouter/openai/gpt-4o-mini` `n=29` total / `12` main) | Haiku **86.4%** main (`44/48 = 91.7%` overall); GPT-4o-mini **75.0%** main (`23/29 = 79.3%` overall); halted when OpenRouter account credits exhausted | Honest sample & caveats recorded |
