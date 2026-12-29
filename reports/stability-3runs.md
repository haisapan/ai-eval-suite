## Multi-run stability (3 runs: run-1, run-2, run-3)

| variant | run-1 | run-2 | run-3 | mean | min–max | spread | always pass | always fail | flaky |
|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash@v1_baseline | 75.0% | 80.6% | 80.6% | 78.7% | 75.0%–80.6% | 5.6 pp | 26 | 6 | 4 |
| deepseek-v4.1-flash@v2_improved | 97.2% | 94.4% | 88.9% | 93.5% | 88.9%–97.2% | 8.3 pp | 30 | 0 | 6 |
| mistral-small-2603@v1_baseline | 58.3% | 58.3% | 58.3% | 58.3% | 58.3%–58.3% | 0.0 pp | 19 | 12 | 5 |
| mistral-small-2603@v2_improved | 38.9% | 47.2% | 41.7% | 42.6% | 38.9%–47.2% | 8.3 pp | 13 | 18 | 5 |
| qwen3.8-flash@v1_baseline | 55.6% | 61.1% | 55.6% | 57.4% | 55.6%–61.1% | 5.5 pp | 16 | 12 | 8 |
| qwen3.8-flash@v2_improved | 94.4% | 83.3% | 88.9% | 88.9% | 83.3%–94.4% | 11.1 pp | 28 | 1 | 7 |

- **deepseek-v4.1-flash@v1_baseline** flaky (4): bilingual_cx_qa/cx-01 (PFP), bilingual_cx_qa/cx-02 (FPF), bilingual_cx_qa/cx-03 (FPP), order_intake/ord-05 (FPP)
- **deepseek-v4.1-flash@v2_improved** flaky (6): bilingual_cx_qa/cx-01 (PPF), bilingual_cx_qa/cx-08 (PPF), bilingual_cx_qa/cx-12 (PFP), order_intake/ord-06 (PPF), order_intake/ord-10 (PFP), order_intake/ord-11 (FPF)
- **mistral-small-2603@v1_baseline** flaky (5): bilingual_cx_qa/cx-06 (PFF), bilingual_cx_qa/cx-09 (FPF), bilingual_cx_qa/cx-11 (FPF), bilingual_cx_qa/cx-12 (FFP), order_intake/ord-07 (PFP)
- **mistral-small-2603@v2_improved** flaky (5): bilingual_cx_qa/cx-05 (PPF), bilingual_cx_qa/cx-12 (FPP), order_intake/ord-05 (FFP), order_intake/ord-10 (FPF), rag_bilingual/rag-08 (FPF)
- **qwen3.8-flash@v1_baseline** flaky (8): bilingual_cx_qa/cx-02 (PFP), bilingual_cx_qa/cx-03 (FPP), bilingual_cx_qa/cx-08 (PPF), bilingual_cx_qa/cx-09 (FPF), bilingual_cx_qa/cx-11 (PPF), order_intake/ord-01 (FPF), order_intake/ord-05 (PFP), order_intake/ord-09 (FPP)
- **qwen3.8-flash@v2_improved** flaky (7): bilingual_cx_qa/cx-04 (PFP), bilingual_cx_qa/cx-09 (FPF), bilingual_cx_qa/cx-11 (PPF), bilingual_cx_qa/cx-12 (PFP), order_intake/ord-10 (PFP), order_intake/ord-11 (PFP), rag_bilingual/rag-09 (PFF)
