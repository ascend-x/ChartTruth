# Manual Fixes & Added Guards

Every issue discovered during automated testing was resolved with a permanent code guard rather than a one-off manual edit:

1. **Vega legend XML nesting (`verify/bar.py`):** Initial legend extraction assumed one `role-legend-symbol` per `role-legend-entry`, which failed on `gbar`, `sbar`, and `mline` where `role-legend-entry` wraps a `role-scope` containing multiple `<g>` items. Fixed by iterating over `role-scope` children and pairing every symbol fill with its label.
2. **Log-axis residual normalization (`verify/verifier.py`):** Initial log-axis error divided `log10` residual by data span (`min 0.5`), rejecting valid `nice: true` multi-decade log charts (`0.6%–0.8%`). Fixed by normalizing `log10` error by the calibrated `log10` tick span (`val_axis.tick_span`), yielding `<= 0.44%` across 1,400 charts.
3. **Truncated-bar SVG clipping (`verify/raster.py`):** Truncated bars emit unclipped SVG rect paths masked by a plot-frame `clipPath`. Fixed by clipping SVG rects to the `role-frame` background bbox and applying `3x3` morphological closing across dashed reference lines (`<= 0.5 px` max discrepancy).
4. **Reproducibility path leakage (`dataset.py`, `metamorphic.py`):** Storing output-directory prefixes in `items.jsonl` caused `repro-a` and `repro-b` item hashes to differ. Fixed by storing relative paths (`images/...`, `svg/...`) and resolving relative to `data_dir` at evaluation time.
5. **Parquet mixed-type serialization (`analyze.py`):** `gold` and `parsed_answer` hold numbers, booleans, strings, and lists. Serializing mixed columns consistently before `to_parquet()` prevents `ArrowInvalid` conversion errors.
