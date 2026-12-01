# Benchmark results

25 questions · generator = MODEL_STRONG (`gpt-4o`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 2.5 / 10 · fast 0.15 / 0.6

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 22% | 0% | 1.79 | 1.0 | 52 / 77 | 0.0009 | 0 |
| flat | 96% | 93% | 1.73 | 1.0 | 1005 / 59 | 0.0031 | 0 |
| agentic | 98% | 92% | 3.44 | 2.2 | 1887 / 94 | 0.0027 | 0 |
| wiki | 64% | 86% | 1.24 | 1.0 | 1028 / 33 | 0.0029 | 0 |
| graph | 76% | 74% | 1.43 | 1.0 | 2509 / 48 | 0.0068 | 0 |
| hybrid | 86% | 98% | 1.42 | 1.0 | 2685 / 54 | 0.0073 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 25% | 75% | 100% | 75% | 75% | 75% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 50% | 100% | 100% | 83% | 67% | 83% |
| multi_hop (n=4) | 12% | 100% | 100% | 62% | 62% | 75% |
| single_hop (n=13) | 15% | 100% | 100% | 50% | 81% | 92% |
| unanswerable (n=2) | 50% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 132 | 198102 / 32870 | 485.0 | 0.3187 |
| graph | 110 | 109957 / 67267 | 521.7 | 0.9476 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q03 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q04 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q05 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q06 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q07 | aggregation | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 | 0.5 |
| q08 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q09 | cross_component | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| q10 | cross_component | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q11 | conflict | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q12 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q13 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 0.5 | 0.5 |
| q14 | cross_component | 0.0 | 1.0 | 1.0 | 0.5 | 0.0 | 1.0 |
| q15 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q16 | single_hop | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q17 | multi_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.0 | 0.0 |
| q18 | multi_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q19 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 0.0 | 0.5 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q21 | aggregation | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q22 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q23 | multi_hop | 0.0 | 1.0 | 1.0 | 0.0 | 0.5 | 1.0 |
| q24 | unanswerable | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
