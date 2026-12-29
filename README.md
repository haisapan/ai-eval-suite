# In-house AI Evaluation & Regression Suite

A small, dependency-light Python suite I use to validate LLM features before they ship and to pick
models: bilingual (Chinese / English) golden sets, deterministic graders plus an LLM-as-a-judge,
baseline-vs-candidate diffs, multi-run stability, a black-box adapter for testing a deployed system
end to end, and a CI gate that blocks a release on critical regressions.

Everything below comes from real runs on **2026-12-20**, re-graded on **2026-12-29** with refined
rules and judge rubric (`rubric-v2`) on the same frozen answers (no answer was regenerated):

- **3 independent runs** of 3 models from 3 vendors × 2 prompt versions × 36 golden cases
  (3 × 216 graded answers), each answer also scored by a judge model from a fourth vendor.
- **A live black-box run** against the public knowledge-base trial at `kb.yoitao.com`: 8 bilingual
  questions sent to the deployed system, its answers, citations and quotes checked end to end.
- **A grader refinement loop**: the 26 answers where rules and judge disagreed were adjudicated by
  three AI reviewers (no human labels), the rules and rubric were fixed from that, and all 648 + 8
  frozen answers were re-graded offline with `eval-suite rejudge`.

The golden sets are a **Sample Evaluation Set** written for this suite (fictional companies,
customers and policies), not client data. The live set uses the public Sample documents of the
knowledge-base trial (a fictional trading company).

| Evidence | Where |
|---|---|
| Live HTML report (same file as below) | [eval.yoitao.com](https://eval.yoitao.com) |
| Single-file HTML report (comparison, 3-run stability, live target, calibration status) | [`reports/benchmark-report.html`](reports/benchmark-report.html) (opens offline) |
| Regression diff and gate output, run 1 | [`reports/regression-diff.md`](reports/regression-diff.md) |
| Multi-run stability (3 runs) | [`reports/stability-3runs.md`](reports/stability-3runs.md), [`.json`](reports/stability-3runs.json) |
| Raw results per run (every answer, check, judge score, latency, tokens, cost) | [`run-2026-12-20/`](reports/run-2026-12-20/), [`-r2/`](reports/run-2026-12-20-r2/), [`-r3/`](reports/run-2026-12-20-r3/) |
| Live run on `kb.yoitao.com` (raw results, judge history) | [`reports/kb-live-2026-12-20/`](reports/kb-live-2026-12-20/) |
| Multi-model adjudication of the 26 rule/judge disagreements (no human labels) | [`reports/adjudication-26.md`](reports/adjudication-26.md), [`ai_adjudication.jsonl`](reports/ai_adjudication.jsonl) |
| Grader & rubric v1 → v2: per-answer flips of every run | [`flips.md`](reports/run-2026-12-20/flips.md) ([r2](reports/run-2026-12-20-r2/flips.md), [r3](reports/run-2026-12-20-r3/flips.md)); rubric-v1 results archived in [`reports/judge-history/rubric-v1/`](reports/judge-history/rubric-v1/) |
| Human review queue (blank verdicts, full answer text) | [`human_review_sample.csv`](reports/run-2026-12-20/human_review_sample.csv) · Human calibration: pending (0 human labels) |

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
        C[("Request-hash cache<br/>= checkpoint / resume<br/>salted by --run-tag")]
        P["Providers<br/>OpenAI-compatible · Anthropic · Gemini<br/>keys from env only"]
        T["HttpTarget<br/>whitelisted deployed system<br/>question only, black box"]
        RJ["rejudge<br/>frozen answers → current<br/>rules and rubric, no generation"]
    end
    subgraph Grading["Hybrid grading"]
        G["Deterministic graders<br/>schema · citations · order lines<br/>refusal · hand-off · language"]
        J["LLM judge<br/>accuracy · faithfulness ·<br/>bilingual quality · completeness"]
    end
    subgraph Outputs
        RES["results.jsonl<br/>latency · tokens · cost"]
        HR["Human-review CSV<br/>disagreements first"]
        DIFF["Diff & gate<br/>fixed / regressed / critical<br/>exit code for CI"]
        STAB["Multi-run stability<br/>spread · flaky cases"]
        CAL["Calibration<br/>agreement · Cohen's κ"]
        HTML["Static HTML report"]
    end
    DS --> R
    PV --> R
    CFG --> R
    R <--> C
    R --> P
    R --> T
    P --> G
    T --> G
    G --> J --> RES
    RES --> HR --> CAL
    RES --> DIFF
    RES --> STAB
    RES --> HTML
    RES --> RJ --> G
```

| Module | Responsibility |
|---|---|
| `dataset.py` | Loads and validates golden sets; renders retrieved documents per case |
| `providers.py` | One async `complete()` over OpenAI-compatible, Anthropic and Gemini APIs; retries, latency, tokens, cost. `HttpTarget` for a deployed system under test |
| `runner.py` | Fans out every model × prompt × case under a semaphore; request-hash cache doubles as checkpoint; `run_tag`, `engine_version` and `rubric_version` on every record. `rejudge_records` re-grades frozen answers with no generation path |
| `graders.py` | Deterministic checks on JSON field paths; schema check is always critical; citations and quotes checked against a target's own corpus |
| `judge.py` | Versioned rubric, judge contract (task + schema + reviewer notes), strict reply validation, pass rule (applied in code), human-review export, calibration against human verdicts (agreement, Cohen's κ, confusion matrix) |
| `compare.py` | Summaries, p50/p95, failure layers (contract / rules / judge / judge error), baseline-vs-candidate diff, gate, multi-run stability, re-grade flips |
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

**LLM-as-a-judge** (`judge.py`, `rubric-v2`): the judge gets the dataset-level acceptance contract
(task, output schema, input and context, reviewer notes) and the answer, never the prompt version
under test, so v1 and v2 answers face the same contract. It writes deductions first, then scores
accuracy, faithfulness, bilingual quality and completeness from 1 to 5. The pass rule is applied in
code, not by the judge: every score ≥ 3, accuracy ≥ 4, faithfulness ≥ 4; the rubric's anchors draw
the same line (4 = shippable as-is, 3 or below on accuracy/faithfulness = not shippable). It must
re-read the answer before deducting an omission, not require fields the schema does not define,
treat reviewer notes as the grading standard rather than facts known to the customer, apply each
policy clause only to its own situation, and not invent dates when the input gives none. Replies are
validated (four integer scores 1–5); an invalid reply is retried once, then recorded as a
`judge_error` and counted apart from real failures. A case passes only when every deterministic
check and the judge pass.

**Human in the loop**: `human_review_sample.csv` lists every case where the rules and the judge
disagree (never truncated), then a seeded random fill-up, with the full answer text and blank
`human_verdict` / `human_notes` columns. `eval-suite calibrate` turns the filled-in file into
judge–human and rule–human agreement, Cohen's κ, a 2×2 confusion matrix and the list of
disagreements. No person has filled it in yet: **Human calibration: pending (0 human labels).**

## Benchmark results (2026-12-20 answers, rubric-v2 grading)

Models under test, all called through OpenRouter's OpenAI-compatible endpoint with temperature 0 and
reasoning off: `deepseek/deepseek-v4.1-flash`, `qwen/qwen3.8-flash`, `mistralai/mistral-small-2603`.
Judge: `moonshotai/kimi-k2.5`, chosen because it is from none of those vendors. OpenAI, Google and
Anthropic models were not available to the API account used for this run, so they are not in the
table; the suite has native Anthropic and Gemini adapters (unit-tested, not used in this run).

| Variant | Pass | Rules | Judge | RAG | Orders | CX | p50 ms | p95 ms | Answer cost | Critical fails |
|---|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash @ v1 | 75.0% | 83.3% | 77.8% | 83.3% | 66.7% | 75.0% | 1,229 | 1,965 | $0.0044 | 4 |
| deepseek-v4.1-flash @ v2 | **97.2%** | 100% | 97.2% | 100% | 91.7% | 100% | 996 | 1,693 | $0.0052 | **0** |
| qwen3.8-flash @ v1 | 55.6% | 61.1% | 58.3% | 83.3% | 8.3% | 75.0% | 2,294 | 4,794 | $0.0054 | 13 |
| qwen3.8-flash @ v2 | **94.4%** | 94.4% | 94.4% | 91.7% | 100% | 91.7% | 1,937 | 2,957 | $0.0065 | 2 |
| mistral-small-2603 @ v1 | 58.3% | 63.9% | 61.1% | 58.3% | 66.7% | 50.0% | 1,248 | 1,934 | $0.0039 | 9 |
| mistral-small-2603 @ v2 | 38.9% | 44.4% | 41.7% | 33.3% | 58.3% | 25.0% | 1,097 | 1,721 | $0.0037 | 8 |

Run 1 of 3; the 3-run means are below. Latency is wall time per API call through one gateway. One
full pass (216 answers + 216 judge calls) cost about **$0.25** (answers $0.029 when generated on
2026-12-20, rubric-v2 judge $0.216, billed cost reported by the gateway). Judge errors: 0 in all
three runs after one retry (4 invalid replies were retried).

### What the diff says (v1_baseline → v2_improved)

| Model | Fixed | Regressed | Gate (min pass 80%, no critical regression) |
|---|---|---|---|
| deepseek-v4.1-flash | 8 | 0 | **PASS** (75.0% → 97.2%) |
| qwen3.8-flash | 15 | 1 (critical: `rag-06`) | **FAIL** — critical regression despite +38.9 pp |
| mistral-small-2603 | 1 | 8 (critical: `ord-09`) | **FAIL** — pass rate 38.9% and a critical regression |

- **Where v2 helped.** Refusal traps answered correctly went from 3/4 to 4/4 (DeepSeek) and 2/4 to
  4/4 (Qwen); hand-off cases from 1/3 to 2/3 (DeepSeek) and 0/3 to 3/3 (Qwen). Qwen v1 failed the
  order schema 9 times (`null` where the contract needs a boolean flag); v2's explicit contract and
  JSON mode removed all of them, taking Qwen's order intake from 8.3% to 100%. Critical failures
  across the three models fell from 26 to 10.
- **An honest trade-off.** Qwen v2 over-refused `rag-06` (a 12-hour Shanghai–Frankfurt flight and the
  premium-economy rule): the new refusal boundary's example "domestic → overseas" made it treat a
  rule with no domestic restriction as domestic-only. The gate blocks this even though the pass rate
  rose by 33 points, which is the point of a critical-regression gate.
- **A prompt that hurts one model.** Under v2, Mistral Small answered in Chinese on 10 of the 12
  English cases that carry a language check (0 under v1). The v2 tone rules include Chinese text, and this model drifted into Chinese. On this
  evidence v2 should not ship for Mistral; the next prompt iteration would move the Chinese tone
  guidance into English or into a language-conditional block, and rerun.
- **What the judge adds.** DeepSeek v1 wrote "8 折（即 12% off）" for a 12% discount — the
  required "12%" was present, so the rule check passed, but 12% off is 88 折 (8.8 折); the judge
  caught it. Under rubric-v1, DeepSeek v2's two "regressions" (`cx-04`, `cx-10`) passed every rule
  and failed only on debatable judge scores of 3; the three AI reviewers judged both shippable, and
  rubric-v2 passes them. Rules and judge disagreed on 26 of 216 answers under rubric-v1 and on 14
  under rubric-v2 (see the next two sections).

### Multi-run stability (3 runs)

Run 1 is the original run; runs 2 and 3 repeat it with `--run-tag run-2` / `run-3`, which salts the
request cache so every call is fresh (same models, prompts, cases, temperature 0, same judge).

| Variant | Run 1 | Run 2 | Run 3 | Mean | Min–max | Spread | Always pass | Always fail | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash @ v1 | 75.0% | 80.6% | 80.6% | 78.7% | 75.0–80.6% | 5.6 pp | 26 | 6 | 4 |
| deepseek-v4.1-flash @ v2 | 97.2% | 94.4% | 88.9% | **93.5%** | 88.9–97.2% | 8.3 pp | 30 | 0 | 6 |
| qwen3.8-flash @ v1 | 55.6% | 61.1% | 55.6% | 57.4% | 55.6–61.1% | 5.5 pp | 16 | 12 | 8 |
| qwen3.8-flash @ v2 | 94.4% | 83.3% | 88.9% | 88.9% | 83.3–94.4% | 11.1 pp | 28 | 1 | 7 |
| mistral-small-2603 @ v1 | 58.3% | 58.3% | 58.3% | 58.3% | 58.3–58.3% | 0.0 pp | 19 | 12 | 5 |
| mistral-small-2603 @ v2 | 38.9% | 47.2% | 41.7% | 42.6% | 38.9–47.2% | 8.3 pp | 13 | 18 | 5 |

- **Temperature 0 is not deterministic.** 4–8 of 36 cases flip between runs for every variant (most
  in the customer-care set, where the judge weighs tone and promises). One case is 2.8 points, so a
  single-run difference below ~6–11 points is noise; the flaky-case list per variant is in
  [`reports/stability-3runs.md`](reports/stability-3runs.md). Under rubric-v1 the 3-run means were
  75.0 / 94.4 / 57.4 / 87.0 / 53.7 / 39.8% in the same order
  ([archived](reports/judge-history/rubric-v1/stability-3runs.md)).
- **The ship decisions held in all 3 runs, under both rubrics.** Gate (min pass 80%, no critical
  regression): DeepSeek v1 → v2 **PASS ×3**; Qwen **FAIL ×3**, each time on the same critical
  regression `rag-06`; Mistral **FAIL ×3** (pass rate 39–47% and `ord-09`, plus `cx-09` in run 2).
- **Cost.** Generating the answers cost $0.029 / $0.028 / $0.026 per run on 2026-12-20; the
  rubric-v2 judge cost $0.216 / $0.200 / $0.197 per run (billed cost reported by the gateway).

## Grader & rubric refinement (rubric-v1 → v2)

The rubric-v1 judge and the rules disagreed on 26 answers of run 1. Instead of trusting either side,
those 26 were adjudicated (next section), the root causes were fixed in the graders, and every frozen
answer was re-graded offline:

```bash
eval-suite rejudge --source reports/judge-history/rubric-v1/run-2026-12-20 --out reports/run-2026-12-20 --rules-only  # rules first, $0
eval-suite rejudge --source reports/judge-history/rubric-v1/run-2026-12-20 --out reports/run-2026-12-20               # rules + judge
```

`rejudge` reads the answers from `results.jsonl` and builds only the judge client, so it cannot
regenerate an answer; generation latency, tokens and cost are copied from the source, the new judge
cost is recorded separately, and `flips.md` / `flips.json` list every answer whose rule, judge or
final verdict changed.

| What was wrong (rubric-v1) | Fix |
|---|---|
| Judge could not see the output schema: asked for fields that do not exist (`delivery_date`), and could not tell a broken JSON contract from a wrong answer | Schema and dataset-level task in the judge's context; "do not require fields the schema does not define"; a schema-allowed `null` is fine unless the task requires a value |
| Rubric said 3 = "minor slip", code failed any accuracy/faithfulness 3 | Anchors redrawn at "shippable": 4 = shippable, ≤ 3 = not; the code pass rule is written into the rubric; `judge_pass()` unchanged |
| Judge reported omissions that were in the answer; used reviewer notes as customer facts; applied the booking clause to a complaint | Guards: re-read before deducting an omission, notes are the grading standard, each clause only in its scope, no invented dates |
| A malformed judge reply counted as a failed answer | Integer 1–5 validation, one retry, then `judge_error`, counted apart |
| Rules required restating what the customer already knew (`cx-05` receipt, `rag-12` "15 days") | Check the answer instead (exchange window "30"; shipping and room size) |
| Rules missed a quantity booked while pieces vs cases was open (`ord-06`), a refusal that invents a rule (`rag-07–10`), the repair period (`cx-03`), the hand-off flag (`ord-04`) | `ord-06`: qty must stay `null`, unit `case` or `null` (critical); refusal traps must say the documents do not cover it; `cx-03` checks 4–6 weeks; `ord-04` checks `handoff=false` |

**Hold-out check on the 15 adjudicated must-block answers: 15 / 15 still fail** under the new rules
and rubric. Across the three runs (648 answers) no answer that failed both rules and judge before
passes now. Run 1: 26 flips (8 fail → pass, 3 pass → fail); run 2: 23 (9 / 5); run 3: 25 (8 / 4).
Each flip was read. Residual judge noise found in that review is left visible rather than tuned
away on the development set: the new judge still fails `ord-11` answers for not listing an
out-of-catalog product as an order line, and passed one `cx-09` answer (run 2, Qwen v2) that
suggests an unlisted "local authorized dealer". Re-judging 3 × 216 answers cost **$0.616** and the
8 live answers $0.057 (total $0.674, billed by the gateway).

## Multi-model disagreement adjudication (no human labels)

[`reports/adjudication-26.md`](reports/adjudication-26.md) records how three AI reviewers (Claude
Opus 5.5, Codex GPT-6.1 SOL, Gemini) adjudicated the 26 disagreements of run 1 in two rounds (an
independent blind review, then cross-examination and a final vote): **11 pass, 15 fail**, 25 of 26
unanimous, `#3` (ord-06, DeepSeek v2, qty and unit both `null`) passed 2:1 with Claude's dissent kept
in the record. 6 of the 26 are **structural contract failures** (Qwen v1 writing `handoff: null`
where the schema needs a boolean: content right, JSON unusable by the order system); 20 are
**semantic disagreements** about the answer itself.

Every row carries `human_reviewed: false` and `reference_source: 3_model_adjudication`. It is a
reference for fixing the graders, not human calibration, and no agreement statistic is computed on
it: the rows were picked because two graders disagreed. Against it, the final verdict of the graders
matches on 15 / 26 under rubric-v1 and 23 / 26 under rubric-v2; the 3 remaining (#2, #12, #26) are
answers the reviewers passed and the new judge still fails (too strict, not a leak).

## Live system target: `kb.yoitao.com` (black box)

`HttpTarget` tests a deployed system the way a user reaches it. The config names a target id from
a whitelist ([`eval.kb-live.yaml`](eval.kb-live.yaml)); the adapter accepts only an `https://host`
and paths on that host, follows no redirects, caps each response at 64 KB and each question at a
total timeout (30 s by default, 150 s for this agent-style target), and never retries a question
(each one spends the site's visitor quota). It sends **only the question**: no system prompt, no
expected answer, no checks. For `kb.yoitao.com` it opens an anonymous visitor session, posts the
question to the public knowledge-base Q&A, polls until the answer is finished, and returns the
answer, the cited document titles and the quoted passages.

The set ([`datasets/kb_live_eval.yaml`](datasets/kb_live_eval.yaml)) has 8 questions written from the
site's public Sample documents (5 English, 17 Chinese): Chinese, English and mixed questions, two
multi-document questions, and two refusal traps the library does not cover (UL certification and US
market access; courier company and tracking website). The site allows 10 questions per visitor and
20 per IP per day, so the run used 8, one at a time.

| Metric (8 questions, 2026-12-20) | Result |
|---|---|
| End-to-end pass (rules and judge) | **8 / 8** |
| Rule checks (schema, citations ⊆ corpus with required documents, quotes, facts, language) | 8 / 8 |
| Required documents cited, none invented (6 answerable questions) | 6 / 6 |
| Returned quotes found word for word in the public documents | 53 / 53 |
| Refusal traps answered "not in the library" without inventing | 2 / 2 |
| Latency, question → finished answer (p50 / p95) | 15.8 s / 22.0 s (10.2–22.0 s) |
| Errors, timeouts, rate limits | 0 |

The first request was refused with **HTTP 403 `bad_origin`** (the site checks the `Origin` of
writes); no question had been admitted, so no quota was used. The adapter now sends the target's own
origin, as its web page does.

**The judge was the unstable part.** The same 8 answers (replayed from the cache; no new questions
to the site) were judged three times as the judge's context was fixed:

| Judge pass | Judge context | Judge pass | Rules |
|---|---|---|---|
| 1 | documents relevant to each question only | 3 / 8 | 8 / 8 |
| 2 | full text of all 22 library documents | 5 / 8 (1 judge output cut off at 900 tokens) | 8 / 8 |
| 3 | full library, judge `max_tokens` 2000 | 8 / 8 | 8 / 8 |
| current | pass 3 + rubric-v2 (schema, anchors, guards) | 8 / 8 | 8 / 8 |

In pass 1 the judge called citations of other real library documents "invented"; 50 of the 53
quotes were in the public documents word for word and the other 3 were spec-sheet rows the system
re-renders as `row N | column: value`, which is why the `grounded` check accepts that form when every
value is in the source. In pass 2 the judge still marked a verbatim warranty quote as missing.
Passes 1–3 are kept in [`judge-history/`](reports/kb-live-2026-12-20/judge-history/). The
judge context for `live-zh-01` was widened after its first answer was seen; the other 7 questions'
contexts were fixed before they were asked. Live judge verdicts are therefore not trusted on their
own; the deterministic checks are the stable signal, and judge disagreements go to human review.

## Judge calibration

**Human calibration: pending (0 human labels).** The review queue
[`run-2026-12-20/human_review_sample.csv`](reports/run-2026-12-20/human_review_sample.csv) lists the
14 rule/judge disagreements left under rubric-v2 first, then a seeded random fill-up, with the full
answer text and blank verdicts. The rubric-v1 sheet of the original 26 is archived in
[`judge-history/rubric-v1/calibration-26-review.md`](reports/judge-history/rubric-v1/calibration-26-review.md).
Agreement and Cohen's κ are reported only from human verdicts; the multi-model adjudication above is
not used for them. After review:

```bash
eval-suite calibrate --review-csv reports/run-2026-12-20/human_review_sample.csv \
  --json reports/calibration.json --markdown reports/calibration.md
```

### Limits

- Three runs per variant at temperature 0; the spread above is the noise floor for these sets.
- One judge model, not yet calibrated against a completed human review; on long live answers its
  verdict moved with its context (see above). Rubric-v2 was developed on the 26 disagreements of
  run 1; runs 2 and 3 share the same cases, so they are a repeat check, not an independent hold-out.
- 36 cases is a regression set for these three task types, not a general model ranking. The live
  set is 8 questions because of the site's daily quota.
- All answers were generated on 2026-12-20 and re-graded on 2026-12-29 by `eval-suite rejudge`;
  latency and answer cost are the values measured at generation time. Every record has `run_tag`,
  `engine_version` and `rubric_version`.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q                                   # 60 tests, no network, no API key

export OPENROUTER_API_KEY=...               # or point api_key_env at your own provider
eval-suite run --out results/latest          # all models × prompts × cases, with judge
eval-suite run --run-tag run-2 --out results/run-2   # a fresh repeat run (cache salted by the tag)
eval-suite run --limit 2 --no-judge          # quick smoke run
eval-suite rejudge --source results/latest --out results/latest-v2   # re-grade frozen answers (no generation)
eval-suite compare --results results/latest \
  --baseline deepseek-v4.1-flash@v1_baseline --candidate deepseek-v4.1-flash@v2_improved \
  --min-pass-rate 0.8 --markdown reports/diff.md      # exits 1 when the gate fails
eval-suite stability --runs results/latest results/run-2 --markdown reports/stability.md
eval-suite calibrate --review-csv results/latest/human_review_sample.csv --json reports/calibration.json
eval-suite report --results results/latest --runs results/latest results/run-2 \
  --calibration reports/calibration.json --out reports/benchmark-report.html

eval-suite run --config eval.kb-live.yaml --run-tag kb-live --out results/kb-live   # live black-box run
```

Re-running is cheap: every finished call is cached under the hash of its exact request, so an
interrupted run resumes where it stopped and a prompt change re-calls only the affected cases.
`--run-tag` makes a repeat run call every model again (and resume within that run); `--no-cache`
skips the cache.

To call a vendor directly, change a model's `provider` to `anthropic` or `gemini` and its
`api_key_env` to the variable that holds that key. Keys are read only from the environment; they are
never written to the cache, results or report.

## CI gate

[`.github/workflows/eval-regression.yml`](.github/workflows/eval-regression.yml):

1. **Every push and pull request** runs `pytest` (no key), then `regression-gate` for the model we
   ship: `eval-suite compare` on the committed run, `deepseek-v4.1-flash` v1 → v2, min pass rate
   0.8, fail on any critical regression.
2. **Manual dispatch, mode `gate`** runs `regression-gate` for any models on any committed run
   directory, no key and no spend. With all three models it passes DeepSeek and blocks Qwen
   (critical regression `rag-06`) and Mistral (pass rate 38.9%, critical regression `ord-09`); the
   diff of each goes to the job summary and an artifact.
3. **Manual dispatch, mode `live`** runs the golden sets against the real models (repository secret
   `OPENROUTER_API_KEY`), applies the same gate, and uploads the HTML report, diffs, raw results and
   human-review sample.

**Recorded runs:**

| Run | Trigger | Result |
|---|---|---|
| [52528804208](https://github.com/haisapan/ai-eval-suite/actions/runs/52528804208) | push to `main` (rubric-v2 results, 2026-12-29) | ✓ unit-tests (60 passed) · ✓ regression-gate DeepSeek (Gate: PASS, 75.0% → 97.2%) |
| [52529297806](https://github.com/haisapan/ai-eval-suite/actions/runs/52529297806) | dispatch, mode `gate`, all 3 models on `reports/run-2026-12-20` (rubric-v2) | ✓ DeepSeek PASS · ✗ Qwen FAIL (`critical regressions: rag-06`, exit 1) · ✗ Mistral FAIL (`pass rate 38.9% is below the 80.0% threshold`, `critical regressions: ord-09`, exit 1) |
| [50591392410](https://github.com/haisapan/ai-eval-suite/actions/runs/50591392410), [50591409472](https://github.com/haisapan/ai-eval-suite/actions/runs/50591409472) | push and gate dispatch on the rubric-v1 results (2026-12-20) | same decisions: DeepSeek PASS (77.8% → 91.7%), Qwen FAIL (`rag-06`), Mistral FAIL (33.3%, `ord-09`) |

## Layout

```
eval.yaml                   models, judge, datasets, prompts, comparison pairs
eval.kb-live.yaml           live black-box run: targets whitelist, judge, concurrency 1
datasets/                   3 golden sets + kb_live_eval (YAML)
prompts/                    v1_baseline, v2_improved, live_passthrough
src/eval_suite/             engine (see module table above)
tests/                      pytest, no network
.github/workflows/          CI: unit tests, regression gate, optional live run
reports/
  benchmark-report.html     single-file report
  regression-diff.md        run 1 gate output (rubric-v2)
  stability-3runs.md/.json  3-run stability (rubric-v2)
  adjudication-26.md        multi-model adjudication of the 26 disagreements (no human labels)
  ai_adjudication.jsonl     the same, one JSON object per row
  calibration.json          calibration status (0 human labels so far)
  run-2026-12-20{,-r2,-r3}/ results, run metadata, flips vs rubric-v1, human-review samples
  kb-live-2026-12-20/       live run results; judge-history/ = earlier judge passes
  judge-history/rubric-v1/  rubric-v1 results, diff, stability, report and review sheet
```
