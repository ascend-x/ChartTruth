# Dataset Card — ChartTruth (dev)

- **Schema Version:** 2.0
- **Seed / Config Hash:** `2026` / `fdd5bf4f89a76b54`
- **Verified Charts:** 60 / 60
- **Total Items:** 1126
- **Role Breakdown:** `{'main': 485, 'probe': 581, 'metamorphic': 60}`
- **Rejected Events:** 0
- **Mean SVG Geometry Error:** 0.001825
- **Max SVG Geometry Error:** 0.004199
- **Max Raster Consistency Error:** 0.5 px
- **Items SHA-256:** `6b62860aca572a962e481a3ae5c50bd1f7b2e2e96c64430f8b51a69a9d899f00`
- **SVG Bundle SHA-256:** `fc3c0112e552f2a2d87e6f31bdbb2360fb82fac19ac5ef40c9f3ca29e6890838`

## Stratified Coverage

```json
{
  "axis": {
    "linear_zero": 28,
    "log": 14,
    "truncated": 18
  },
  "chart_type": {
    "bar": 9,
    "gbar": 9,
    "hbar": 9,
    "line": 9,
    "mline": 8,
    "sbar": 8,
    "scatter": 8
  },
  "data_labels": {
    "False": 30,
    "True": 30
  },
  "distractors": {
    "0": 20,
    "1": 20,
    "3": 20
  },
  "gridlines": {
    "False": 30,
    "True": 30
  },
  "label_rotation": {
    "0": 43,
    "45": 17
  },
  "legend_similarity": {
    "distinct": 8,
    "near_gray": 8,
    "none": 35,
    "similar": 9
  },
  "min_gap": {
    "0.035": 12,
    "0.075": 12,
    "0.14": 12,
    "0.25": 24
  },
  "n_items_band": {
    "13-18": 9,
    "3-5": 17,
    "6-8": 17,
    "9-10": 17
  },
  "raster_tier": {
    "clean": 20,
    "hard": 20,
    "mild": 20
  }
}
```

## Generation & Verification Process

1. Stratified sampling over chart types, item counts, minimum relative gaps, axis modes (`linear_zero`, `truncated`, `log`), gridlines, data labels, label rotation, legend similarity, distractors, and raster tiers.
2. Deterministic rendering via Vega-Lite (`vl-convert-python`) with process-global clip ID normalization.
3. Semantic `aria-*` and `role` attributes stripped before SVG geometry calibration (`R² >= 0.999`) and mark recovery (`max_err <= 0.5%`).
4. Clean PNG `@2x` checked against SVG geometry by pixel segmentation (`<= 1.5 px`), then degraded by tier.
5. Every question recomputed from verifier-measured geometry (dual-path truth).

## Intended Use & Limitations

- Synthetic business charts for diagnosing multimodal chart-reasoning strengths and failure modes.
- Not real financial data; numeric tolerances reflect pixel and tick-step resolution.