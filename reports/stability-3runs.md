## Multi-run stability (3 runs: run-1, run-2, run-3)

| variant | run-1 | run-2 | run-3 | mean | min–max | spread | always pass | always fail | flaky |
|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash@v1_baseline | 77.8% | 75.0% | 72.2% | 75.0% | 72.2%–77.8% | 5.6 pp | 24 | 7 | 5 |
| deepseek-v4.1-flash@v2_improved | 91.7% | 97.2% | 94.4% | 94.4% | 91.7%–97.2% | 5.5 pp | 30 | 0 | 6 |
| mistral-small-2603@v1_baseline | 52.8% | 52.8% | 55.6% | 53.7% | 52.8%–55.6% | 2.8 pp | 16 | 13 | 7 |
| mistral-small-2603@v2_improved | 33.3% | 47.2% | 38.9% | 39.8% | 33.3%–47.2% | 13.9 pp | 10 | 18 | 8 |
| qwen3.8-flash@v1_baseline | 58.3% | 58.3% | 55.6% | 57.4% | 55.6%–58.3% | 2.8 pp | 16 | 12 | 8 |
| qwen3.8-flash@v2_improved | 91.7% | 83.3% | 86.1% | 87.0% | 83.3%–91.7% | 8.3 pp | 28 | 2 | 6 |

- **deepseek-v4.1-flash@v1_baseline** flaky (5): bilingual_cx_qa/cx-01 (PFP), bilingual_cx_qa/cx-03 (PFP), bilingual_cx_qa/cx-06 (PPF), bilingual_cx_qa/cx-09 (PPF), order_intake/ord-05 (FPF)
- **deepseek-v4.1-flash@v2_improved** flaky (6): bilingual_cx_qa/cx-01 (PPF), bilingual_cx_qa/cx-04 (FPP), bilingual_cx_qa/cx-08 (PPF), bilingual_cx_qa/cx-10 (FPP), order_intake/ord-06 (FPP), order_intake/ord-11 (PFP)
- **mistral-small-2603@v1_baseline** flaky (7): bilingual_cx_qa/cx-06 (PFF), bilingual_cx_qa/cx-09 (FPF), bilingual_cx_qa/cx-11 (FPF), bilingual_cx_qa/cx-12 (FFP), order_intake/ord-01 (FPP), order_intake/ord-02 (PFP), order_intake/ord-07 (PFP)
- **mistral-small-2603@v2_improved** flaky (8): bilingual_cx_qa/cx-05 (PPF), bilingual_cx_qa/cx-07 (PPF), bilingual_cx_qa/cx-11 (FPF), bilingual_cx_qa/cx-12 (FPP), order_intake/ord-05 (FFP), order_intake/ord-10 (FPP), rag_bilingual/rag-08 (FPP), rag_bilingual/rag-12 (FPF)
- **qwen3.8-flash@v1_baseline** flaky (8): bilingual_cx_qa/cx-01 (PFP), bilingual_cx_qa/cx-03 (FPP), bilingual_cx_qa/cx-06 (PFP), bilingual_cx_qa/cx-08 (PPF), bilingual_cx_qa/cx-09 (FPF), bilingual_cx_qa/cx-11 (PPF), order_intake/ord-01 (FPF), order_intake/ord-05 (PFP)
- **qwen3.8-flash@v2_improved** flaky (6): bilingual_cx_qa/cx-03 (PPF), bilingual_cx_qa/cx-04 (PFP), bilingual_cx_qa/cx-05 (PFP), bilingual_cx_qa/cx-11 (PPF), bilingual_cx_qa/cx-12 (FFP), rag_bilingual/rag-09 (PFF)
