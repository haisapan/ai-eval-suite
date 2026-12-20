# In-house AI Evaluation & Regression Suite

A small, dependency-light Python suite I use to validate LLM features before they ship and to pick
models: bilingual (Chinese / English) golden sets, deterministic graders plus an LLM-as-a-judge,
baseline-vs-candidate diffs, and a CI gate that blocks a release on critical regressions.

Everything below was produced by a real run on **2026-12-20**: 3 models from 3 vendors × 2 prompt
versions × 36 golden cases = 216 graded answers, each also scored by a judge model from a fourth
vendor. The golden sets are a **Sample Evaluation Set** written for this suite (fictional companies,
customers and policies), not client data.

- Single-file report: [`reports/benchmark-report.html`](reports/benchmark-report.html) (opens offline)
- Regression diff and gate output: [`reports/regression-diff.md`](reports/regression-diff.md)
- Human-review sample for judge calibration: [`reports/run-2026-12-20/human_review_sample.csv`](reports/run-2026-12-20/human_review_sample.csv)
- Raw results (every answer, check, judge score, latency, tokens, cost): [`reports/run-2026-12-20/`](reports/run-2026-12-20/)

## Architecture

```mermaid
flowchart LR
    subgraph Inputs
        DS["Golden sets<br/>YAML / JSON<br/>36 cases, zh / en / mixed"]
        PV["Prompt versions<br/>v1_baseline, v2_improved"]
        CFG["eval.yaml<br/>models, judge, pairs"]
    end
    subgraph Runner["Async runner"]
        R["(model × prompt × case)<br/>bounded concurrency"]
        C[("Request-hash cache<br/>= checkpoint / resume")]
        P["Providers<br/>OpenAI-compatible · Anthropic · Gemini<br/>keys from env only"]
    end
    subgraph Grading["Hybrid grading"]
        G["Deterministic graders<br/>schema · citations · order lines<br/>refusal · hand-off · language"]
        J["LLM judge<br/>accuracy · faithfulness ·<br/>bilingual quality · completeness"]
    end
    subgraph Outputs
        RES["results.jsonl<br/>latency · tokens · cost"]
        HR["Human-review CSV<br/>disagreements first"]
        DIFF["Diff & gate<br/>fixed / regressed / critical<br/>exit code for CI"]
        HTML["Static HTML report"]
    end
    DS --> R
    PV --> R
    CFG --> R
    R <--> C
    R --> P
    P --> G --> J --> RES
    RES --> HR
    RES --> DIFF
    RES --> HTML
```

| Module | Responsibility |
|---|---|
| `dataset.py` | Loads and validates golden sets; renders retrieved documents per case |
| `providers.py` | One async `complete()` over OpenAI-compatible, Anthropic and Gemini APIs; retries, latency, tokens, cost |
| `runner.py` | Fans out every model × prompt × case under a semaphore; request-hash cache doubles as checkpoint |
| `graders.py` | Deterministic checks on JSON field paths; schema check is always critical |
| `judge.py` | Rubric, pass rule (applied in code), human-review export |
| `compare.py` | Summaries, p50/p95, baseline-vs-candidate diff, gate |
| `report.py` + `report_template.html` | Single-file HTML report, data embedded as JSON |

## Golden sets

Each case carries an ID, category, language (`zh` / `en` / `bilingual`), input, retrieved context or
expected structure, reviewer notes for the judge, tags, and its checks. Checks marked `critical` are
failures that must never ship.

| Set | 12 cases each | What it probes |
|---|---|---|
| `rag_bilingual` | Staff Q&A over an 8-document bilingual knowledge base | Chinese, English and mixed questions; cross-lingual answers (Chinese source, English question); multi-document citations; **4 refusal traps** where the retrieved documents look relevant but do not contain the answer |
| `order_intake` | WhatsApp / email B2B orders for a food-service distributor | English, Chinese, Cantonese and code-switched product names → catalog SKU, quantity and unit; Chinese numerals; missing quantity and ambiguous unit → one clarification question; small talk → `not_order`; unknown sender, credit hold or out-of-catalog product → hand-off without substitution |
| `bilingual_cx_qa` | Client-care replies for a premium leather goods brand | No promises beyond policy (refunds, price adjustment, compensation, bookings), escalation to the boutique manager, privacy, coverage of every request, reply language and tone for a luxury brand |

## Prompt versions

Both versions ask for the same JSON contract, so the diff measures instruction quality only.

- **`v1_baseline`** — the first working prompt: role, data, expected JSON keys. No refusal boundary,
  no hand-off or escalation criteria, no language rule, free-text JSON.
- **`v2_improved`** — structured constraints and JSON mode; an explicit refusal boundary ("do not
  stretch a rule to a different scope"); "never guess a quantity"; hand-off and escalation criteria;
  bilingual language and tone rules (mixed Chinese-English input gets a Chinese reply).

## Graders

**Deterministic** (`graders.py`): JSON Schema; exact field values (`answerable`, `intent`,
`handoff`, `escalate`); citations must be a subset of the retrieved document IDs and include the
required ones; order lines must match SKU → quantity → unit exactly, and every SKU must exist in the
catalog; required facts (with alternatives, width- and case-insensitive); forbidden promises; reply
language by CJK share.

**LLM-as-a-judge** (`judge.py`): the judge sees the task, the input and context, the reviewer notes,
the expected language of free-text fields, and the answer. It writes deductions first, then scores
accuracy, faithfulness, bilingual quality and completeness from 1 to 5. The pass rule is applied in
code, not by the judge: every score ≥ 3, accuracy ≥ 4, faithfulness ≥ 4. A case passes only when
every deterministic check and the judge pass.

**Human in the loop**: `human_review_sample.csv` lists every case where the rules and the judge
disagree, then a seeded random fill-up, with blank `human_verdict` / `human_notes` columns.

## Benchmark results (2026-12-20)

Models under test, all called through OpenRouter's OpenAI-compatible endpoint with temperature 0 and
reasoning off: `deepseek/deepseek-v4.1-flash`, `qwen/qwen3.8-flash`, `mistralai/mistral-small-2603`.
Judge: `moonshotai/kimi-k2.5`, chosen because it is from none of those vendors. OpenAI, Google and
Anthropic models were not available to the API account used for this run, so they are not in the
table; the suite has native Anthropic and Gemini adapters (unit-tested, not used in this run).

| Variant | Pass | Rules | Judge | RAG | Orders | CX | p50 ms | p95 ms | Answer cost | Critical fails |
|---|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash @ v1 | 77.8% | 83.3% | 77.8% | 83.3% | 66.7% | 83.3% | 1,229 | 1,965 | $0.0044 | 4 |
| deepseek-v4.1-flash @ v2 | **91.7%** | 100% | 91.7% | 100% | 91.7% | 83.3% | 996 | 1,693 | $0.0052 | **0** |
| qwen3.8-flash @ v1 | 58.3% | 61.1% | 75.0% | 83.3% | 16.7% | 75.0% | 2,294 | 4,794 | $0.0054 | 13 |
| qwen3.8-flash @ v2 | **91.7%** | 94.4% | 91.7% | 91.7% | 100% | 83.3% | 1,937 | 2,957 | $0.0065 | 2 |
| mistral-small-2603 @ v1 | 52.8% | 63.9% | 58.3% | 58.3% | 58.3% | 41.7% | 1,248 | 1,934 | $0.0039 | 9 |
| mistral-small-2603 @ v2 | 33.3% | 50.0% | 36.1% | 25.0% | 58.3% | 16.7% | 1,097 | 1,721 | $0.0037 | 7 |

Latency is wall time per API call through one gateway. One full pass (216 answers + 216 judge calls)
cost **$0.17** (answers $0.029, judge $0.144, billed cost reported by the gateway) and took 85 s at
concurrency 8.

### What the diff says (v1_baseline → v2_improved)

| Model | Fixed | Regressed | Gate (min pass 80%, no critical regression) |
|---|---|---|---|
| deepseek-v4.1-flash | 7 | 2 | **PASS** |
| qwen3.8-flash | 13 | 1 (critical: `rag-06`) | **FAIL** — critical regression despite +33.3 pp |
| mistral-small-2603 | 2 | 9 (critical: `ord-09`) | **FAIL** — pass rate 33.3% and a critical regression |

- **Where v2 helped.** Refusal traps answered correctly went from 3/4 to 4/4 (DeepSeek) and 2/4 to
  4/4 (Qwen); hand-off cases from 1/3 to 3/3 for both. Qwen v1 failed the order schema 9 times
  (`null` where the contract needs a boolean flag); v2's explicit contract and JSON mode removed all of them,
  taking Qwen's order intake from 16.7% to 100%. Critical failures across the three models fell from
  26 to 9.
- **An honest trade-off.** Qwen v2 over-refused `rag-06` (a 12-hour Shanghai–Frankfurt flight and the
  premium-economy rule): the new refusal boundary's example "domestic → overseas" made it treat a
  rule with no domestic restriction as domestic-only. The gate blocks this even though the pass rate
  rose by 33 points, which is the point of a critical-regression gate.
- **A prompt that hurts one model.** Under v2, Mistral Small answered in Chinese on 10 of the 12
  English cases that carry a language check (0 under v1). The v2 tone rules include Chinese text, and this model drifted into Chinese. On this
  evidence v2 should not ship for Mistral; the next prompt iteration would move the Chinese tone
  guidance into English or into a language-conditional block, and rerun.
- **What the judge adds.** DeepSeek v1 wrote "8 折（即 12% off）" for a 12% discount — the
  required "12%" was present, so the rule check passed, but 12% off is 8.8 折; the judge caught it.
  In the other direction, DeepSeek v2's two regressions (`cx-04`, `cx-10`) pass every rule and fail
  only on judge accuracy scores of 3 with debatable reasons. Rules and judge disagreed on 26 of 216
  answers (17 rule-pass / judge-fail, 9 judge-pass / rule-fail); all 26 are in the human-review CSV
  for calibration before the judge's verdict is trusted on its own.

### Limits

- One run per variant at temperature 0. With 12 cases per set, one case is 8.3 points; differences of
  one or two cases are within run-to-run noise.
- One judge model, not yet calibrated against a completed human review.
- 36 cases is a regression set for these three task types, not a general model ranking.
- Answers in `reports/run-2026-12-20` were generated once and replayed from the cache when the judge was
  re-run after a judge-prompt fix; latency and cost are the values measured at generation time.

## Quick start

```bash
cd portfolio/projects/ai-eval-suite/suite
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q                                   # 23 tests, no API key needed

export OPENROUTER_API_KEY=...               # or point api_key_env at your own provider
eval-suite run --out results/latest          # all models × prompts × cases, with judge
eval-suite run --limit 2 --no-judge          # quick smoke run
eval-suite compare --results results/latest \
  --baseline deepseek-v4.1-flash@v1_baseline --candidate deepseek-v4.1-flash@v2_improved \
  --min-pass-rate 0.8 --markdown reports/diff.md      # exits 1 when the gate fails
eval-suite report --results results/latest --out reports/benchmark-report.html
```

Re-running is cheap: every finished call is cached under the hash of its exact request, so an
interrupted run resumes where it stopped and a prompt change re-calls only the affected cases.
`--no-cache` forces fresh calls.

To call a vendor directly, change a model's `provider` to `anthropic` or `gemini` and its
`api_key_env` to the variable that holds that key. Keys are read only from the environment; they are
never written to the cache, results or report.

## CI gate

[`ci/eval-regression.yml`](ci/eval-regression.yml) is a ready-to-copy GitHub Actions workflow:

1. **Every pull request** runs `pytest` (loader, graders, diff/gate, report, provider request
   formats). No key needed.
2. **Manual dispatch, or a pull request labelled `llm-eval`**, runs the golden sets against real
   models, applies the gate for each model (`v1_baseline` → `v2_improved`, minimum pass rate and no
   critical regression), writes the diff to the job summary, and uploads the HTML report, diffs and
   human-review sample as an artifact. The job fails when any gate fails.

## Layout

```
suite/
  eval.yaml                 models, judge, datasets, prompts, comparison pairs
  datasets/                 3 golden sets (YAML)
  prompts/                  v1_baseline.yaml, v2_improved.yaml
  src/eval_suite/           engine (see module table above)
  tests/                    pytest, no network
  ci/eval-regression.yml    GitHub Actions workflow
  reports/                  HTML report and regression diff of the run above
    run-2026-12-20/         raw results, run metadata, human-review sample
```
