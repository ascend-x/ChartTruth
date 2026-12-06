# Evaluation Card — ChartTruth

## Headline Accuracy (95% Cluster Bootstrap CI by `spec_id`)

| Model | Accuracy | 95% CI | n | Format Err | Refusal | Mean Latency (ms) | Total Cost (USD) |
|---|---:|---|---:|---:|---:|---:|---:|
| `first_option` | 16.7% | [13.9%, 19.4%] | 485 | 0.0% | 0.0% | 0.1 | 0.00000 |
| `openrouter/anthropic/claude-haiku-4.5` | 86.4% | [55.5%, 97.0%] | 22 | 4.5% | 0.0% | 5389.38 | 0.03498 |
| `openrouter/openai/gpt-4o-mini` | 75.0% | [75.0%, 75.0%] | 12 | 0.0% | 0.0% | 1571.27 | 0.06184 |
| `oracle` | 100.0% | [100.0%, 100.0%] | 485 | 0.0% | 0.0% | 0.1 | 0.00000 |
| `random` | 22.5% | [19.8%, 25.7%] | 485 | 0.0% | 0.0% | 0.1 | 0.00000 |


## Controls & Robustness Summary

### Blind Control (No Image)
- `first_option`: 18.8% (n=80)
- `oracle`: 17.5% (n=80)
- `random`: 20.0% (n=80)



### Mismatched-Image Control
- `first_option`: 18.8% (confident non-refusal: 0.0%, n=80)
- `oracle`: 18.8% (confident non-refusal: 0.0%, n=80)
- `random`: 22.5% (confident non-refusal: 0.0%, n=80)



## Evaluation Contract & Caveats

- Prompt contract: JSON-only `{"answer": <value>, "confidence": <0-1>}`, temperature `0.0`, 1 parse-retry.
- Mock baselines (`oracle`, `random`, `first_option`) verify pipeline ceiling and floor.
- Results apply only to covered synthetic chart types and English templates.