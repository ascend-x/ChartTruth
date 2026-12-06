# Findings — ChartTruth v2

## Headline

- **first_option**: 16.7% (95% cluster CI [13.9%, 19.4%], n=485, format_err=0.0%, refusal=0.0%, latency=0.1ms, cost=$0.00000)
- **openrouter/anthropic/claude-haiku-4.5**: 86.4% (95% cluster CI [55.5%, 97.0%], n=22, format_err=4.5%, refusal=0.0%, latency=5389.38ms, cost=$0.03498)
- **openrouter/openai/gpt-4o-mini**: 75.0% (95% cluster CI [75.0%, 75.0%], n=12, format_err=0.0%, refusal=0.0%, latency=1571.27ms, cost=$0.06184)
- **oracle**: 100.0% (95% cluster CI [100.0%, 100.0%], n=485, format_err=0.0%, refusal=0.0%, latency=0.1ms, cost=$0.00000)
- **random**: 22.5% (95% cluster CI [19.8%, 25.7%], n=485, format_err=0.0%, refusal=0.0%, latency=0.1ms, cost=$0.00000)

## Strengths

- **first_option**: no slice >=90% with n>=10.
- **openrouter/anthropic/claude-haiku-4.5**: axis_mode=linear_zero (100.0%, CI_lo=100.0%, n=15), raster_tier=mild (90.0%, CI_lo=50.0%, n=10), data_labels=False (90.9%, CI_lo=75.0%, n=11)
- **openrouter/openai/gpt-4o-mini**: no slice >=90% with n>=10.
- **oracle**: chart_type=bar (100.0%, CI_lo=100.0%, n=73), chart_type=gbar (100.0%, CI_lo=100.0%, n=78), chart_type=hbar (100.0%, CI_lo=100.0%, n=67), chart_type=line (100.0%, CI_lo=100.0%, n=66), chart_type=mline (100.0%, CI_lo=100.0%, n=77)
- **random**: no slice >=90% with n>=10.

## Weaknesses & Difficulty Axes

- **first_option**: raster={'clean': 0.1928, 'hard': 0.1667, 'mild': 0.1401}, axis={'linear_zero': 0.2105, 'log': 0.2035, 'truncated': 0.0694}
- **openrouter/anthropic/claude-haiku-4.5**: raster={'clean': 1.0, 'hard': 0.6, 'mild': 0.9}, axis={'linear_zero': 1.0, 'log': 0.0, 'truncated': 0.6667}
- **openrouter/openai/gpt-4o-mini**: raster={'clean': 0.75, 'mild': 0.75}, axis={'linear_zero': 0.75}
- **random**: raster={'clean': 0.241, 'hard': 0.2407, 'mild': 0.1911}, axis={'linear_zero': 0.2412, 'log': 0.177, 'truncated': 0.2361}

## Perception vs Reasoning

- **first_option**: probe_acc=1.7%, parent_acc=12.5%, gap=-10.8%, PERCEPTION_ERROR=196, ARITHMETIC_ERROR=0, LUCKY_CORRECT=28
- **openrouter/anthropic/claude-haiku-4.5**: probe_acc=96.2%, parent_acc=100.0%, gap=-3.9%, PERCEPTION_ERROR=0, ARITHMETIC_ERROR=0, LUCKY_CORRECT=0
- **openrouter/openai/gpt-4o-mini**: probe_acc=82.3%, parent_acc=50.0%, gap=+32.4%, PERCEPTION_ERROR=2, ARITHMETIC_ERROR=1, LUCKY_CORRECT=1
- **oracle**: probe_acc=100.0%, parent_acc=100.0%, gap=+0.0%, PERCEPTION_ERROR=0, ARITHMETIC_ERROR=0, LUCKY_CORRECT=0
- **random**: probe_acc=4.8%, parent_acc=22.3%, gap=-17.5%, PERCEPTION_ERROR=173, ARITHMETIC_ERROR=1, LUCKY_CORRECT=50

## Robustness & Image Necessity

- **first_option**: blind=18.8% (n=80), mismatched=18.8% (n=80), metamorphic_consistency=83.3% (n=60)
- **openrouter/anthropic/claude-haiku-4.5**: blind=N/A, mismatched=N/A, metamorphic_consistency=N/A
- **openrouter/openai/gpt-4o-mini**: blind=N/A, mismatched=N/A, metamorphic_consistency=N/A
- **oracle**: blind=17.5% (n=80), mismatched=18.8% (n=80), metamorphic_consistency=100.0% (n=60)
- **random**: blind=20.0% (n=80), mismatched=22.5% (n=80), metamorphic_consistency=0.0% (n=60)

## Calibration & Failure Modes

- **first_option**: ECE=0.3330, overconfident_wrong=0.0%, modes={'CORRECT': 81, 'HALLUCINATED_VALUE': 44, 'LEGEND_SWAP': 20, 'NEIGHBOR_CONFUSION': 40, 'OFF_BY_ONE_CATEGORY': 13, 'OTHER': 55, 'PERCEPTION_ERROR': 196, 'ROUNDING_ONLY': 1, 'SCALE_MISREAD': 1, 'TRUNCATION_IGNORED': 34}
- **openrouter/anthropic/claude-haiku-4.5**: ECE=0.0310, overconfident_wrong=100.0%, modes={'CORRECT': 19, 'FORMAT_ERROR': 1, 'HALLUCINATED_VALUE': 1, 'OTHER': 1}
- **openrouter/openai/gpt-4o-mini**: ECE=0.1750, overconfident_wrong=100.0%, modes={'ARITHMETIC_ERROR': 1, 'CORRECT': 9, 'PERCEPTION_ERROR': 2}
- **oracle**: ECE=0.0000, overconfident_wrong=0.0%, modes={'CORRECT': 485}
- **random**: ECE=0.2753, overconfident_wrong=0.0%, modes={'ARITHMETIC_ERROR': 1, 'CORRECT': 109, 'HALLUCINATED_VALUE': 48, 'LEGEND_SWAP': 21, 'NEIGHBOR_CONFUSION': 32, 'OFF_BY_ONE_CATEGORY': 18, 'OTHER': 59, 'PERCEPTION_ERROR': 173, 'ROUNDING_ONLY': 2, 'SCALE_MISREAD': 3, 'TRUNCATION_IGNORED': 19}

## Validation Summary

- Verified charts: 60 / 60
- Max SVG geometry error: 0.004199
- Max raster consistency error: 0.5 px

## Limitations

- Synthetic Vega-Lite charts across 7 chart types and English analyst templates.
- Results reflect the evaluated model versions, seeds, and tolerance definitions recorded in `manifest.json` and `EVAL_CARD.md`.
