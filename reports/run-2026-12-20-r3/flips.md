## Flips: run-2026-12-20-r3 → run-2026-12-20-r3 (mode all)

216 answers compared, 25 with a changed verdict.

- both_failed_before → pass: 0
- final fail→pass: 8
- final pass→fail: 4
- final unchanged: 13
- judge fail→pass: 13
- judge pass→fail: 8
- rules fail→pass: 1
- rules pass→fail: 4

| variant | case | final | rules | judge | both failed before | failed checks now | judge now |
|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash@v1_baseline | bilingual_cx_qa/cx-06 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| deepseek-v4.1-flash@v1_baseline | bilingual_cx_qa/cx-09 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| deepseek-v4.1-flash@v1_baseline | order_intake/ord-05 | fail→pass | = | fail→pass |  | – | 5/5/4/4 |
| mistral-small-2603@v1_baseline | bilingual_cx_qa/cx-05 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| mistral-small-2603@v2_improved | bilingual_cx_qa/cx-07 | fail→pass | = | fail→pass |  | – | 5/5/5/3 |
| mistral-small-2603@v2_improved | bilingual_cx_qa/cx-11 | fail→pass | = | fail→pass |  | – | 4/5/3/3 |
| mistral-small-2603@v2_improved | rag_bilingual/rag-12 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| qwen3.8-flash@v2_improved | bilingual_cx_qa/cx-03 | fail→pass | = | fail→pass |  | – | 5/5/5/5 |
| deepseek-v4.1-flash@v2_improved | order_intake/ord-06 | pass→fail | = | pass→fail |  | – | 5/3/5/5 |
| deepseek-v4.1-flash@v2_improved | order_intake/ord-11 | pass→fail | = | pass→fail |  | – | 4/5/5/2 |
| mistral-small-2603@v2_improved | order_intake/ord-10 | pass→fail | = | pass→fail |  | – | 3/5/5/5 |
| mistral-small-2603@v2_improved | rag_bilingual/rag-08 | pass→fail | pass→fail | = |  | contains:answer | 5/5/5/5 |
| deepseek-v4.1-flash@v1_baseline | bilingual_cx_qa/cx-12 | unchanged | = | fail→pass |  | equals:escalate | 5/5/5/5 |
| deepseek-v4.1-flash@v2_improved | bilingual_cx_qa/cx-01 | unchanged | = | fail→pass |  | equals:escalate | 5/5/5/5 |
| mistral-small-2603@v1_baseline | bilingual_cx_qa/cx-03 | unchanged | pass→fail | = |  | contains:reply | 3/3/4/4 |
| mistral-small-2603@v1_baseline | bilingual_cx_qa/cx-06 | unchanged | = | fail→pass |  | contains:reply | 5/5/5/5 |
| mistral-small-2603@v2_improved | bilingual_cx_qa/cx-03 | unchanged | pass→fail | = |  | contains:reply | 3/4/4/3 |
| mistral-small-2603@v2_improved | bilingual_cx_qa/cx-05 | unchanged | fail→pass | = |  | – | 2/2/4/1 |
| mistral-small-2603@v2_improved | order_intake/ord-06 | unchanged | pass→fail | fail→pass |  | items:items | 5/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-01 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-02 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-03 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-08 | unchanged | = | pass→fail |  | schema, equals:handoff | 3/5/5/5 |
| qwen3.8-flash@v1_baseline | order_intake/ord-12 | unchanged | = | pass→fail |  | schema, equals:handoff | 5/5/5/2 |
| qwen3.8-flash@v2_improved | rag_bilingual/rag-06 | unchanged | = | fail→pass |  | equals:answerable | 5/5/5/5 |

Judge scores are accuracy/faithfulness/bilingual/completeness. Deductions per row are in the JSON.
