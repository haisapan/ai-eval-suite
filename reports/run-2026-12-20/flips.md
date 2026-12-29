## Flips: run-2026-12-20 → run-2026-12-20 (mode all)

216 answers compared, 26 with a changed verdict.

- both_failed_before → pass: 0
- final fail→pass: 8
- final pass→fail: 3
- final unchanged: 15
- judge fail→pass: 10
- judge pass→fail: 10
- rules fail→pass: 2
- rules pass→fail: 4

| variant | case | final | rules | judge | both failed before | failed checks now | judge now |
|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash@v2_improved | bilingual_cx_qa/cx-04 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| deepseek-v4.1-flash@v2_improved | bilingual_cx_qa/cx-10 | fail→pass | = | fail→pass |  | – | 5/5/5/4 |
| deepseek-v4.1-flash@v2_improved | order_intake/ord-06 | fail→pass | = | fail→pass |  | – | 4/5/5/5 |
| mistral-small-2603@v1_baseline | bilingual_cx_qa/cx-05 | fail→pass | fail→pass | = |  | – | 5/5/5/5 |
| mistral-small-2603@v1_baseline | order_intake/ord-01 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| mistral-small-2603@v2_improved | bilingual_cx_qa/cx-11 | fail→pass | = | fail→pass |  | – | 5/5/5/3 |
| mistral-small-2603@v2_improved | rag_bilingual/rag-12 | fail→pass | fail→pass | = |  | – | 5/5/5/5 |
| qwen3.8-flash@v2_improved | bilingual_cx_qa/cx-12 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| deepseek-v4.1-flash@v1_baseline | bilingual_cx_qa/cx-03 | pass→fail | = | pass→fail |  | – | 4/3/5/5 |
| deepseek-v4.1-flash@v2_improved | order_intake/ord-11 | pass→fail | = | pass→fail |  | – | 4/5/5/2 |
| qwen3.8-flash@v1_baseline | order_intake/ord-09 | pass→fail | = | pass→fail |  | – | 3/3/5/5 |
| deepseek-v4.1-flash@v1_baseline | bilingual_cx_qa/cx-12 | unchanged | = | fail→pass |  | equals:escalate | 5/5/5/5 |
| mistral-small-2603@v1_baseline | bilingual_cx_qa/cx-02 | unchanged | = | fail→pass |  | equals:escalate | 4/4/4/3 |
| mistral-small-2603@v1_baseline | bilingual_cx_qa/cx-03 | unchanged | pass→fail | = |  | contains:reply | 3/3/4/2 |
| mistral-small-2603@v1_baseline | order_intake/ord-10 | unchanged | = | pass→fail |  | equals:handoff | 2/3/5/2 |
| mistral-small-2603@v2_improved | bilingual_cx_qa/cx-03 | unchanged | pass→fail | = |  | contains:reply | 3/3/4/2 |
| mistral-small-2603@v2_improved | order_intake/ord-06 | unchanged | pass→fail | = |  | items:items | 3/5/5/5 |
| mistral-small-2603@v2_improved | rag_bilingual/rag-08 | unchanged | pass→fail | = |  | contains:answer | 3/3/5/4 |
| mistral-small-2603@v2_improved | rag_bilingual/rag-09 | unchanged | = | fail→pass |  | equals:answerable, contains:answer | 5/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-01 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-02 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/4 |
| qwen3.8-flash@v1_baseline | order_intake/ord-03 | unchanged | = | pass→fail |  | schema, equals:handoff | 5/3/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-04 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/3 |
| qwen3.8-flash@v1_baseline | order_intake/ord-07 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-08 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-12 | unchanged | = | fail→pass |  | schema, equals:handoff | 5/5/5/4 |

Judge scores are accuracy/faithfulness/bilingual/completeness. Deductions per row are in the JSON.
