# Multi-model Disagreement Adjudication (no human labels)

Run `run-2026-12-20`: the 26 answers (of 216) where the deterministic rule checks and the rubric-v1 LLM judge disagreed. Each one was adjudicated by three AI reviewers: **Claude Opus 5.5**, **Codex GPT-6.1 SOL** and **Gemini**. Machine-readable record: [`ai_adjudication.jsonl`](ai_adjudication.jsonl).

**What this is and is not.**

- It is a multi-model reference built from the full answers, the datasets' task, schema and policies, and the judge's full reasons.
- It is **not human calibration**. `human_reviewed: false` on every row, `reference_source: 3_model_adjudication`. The `human_verdict` / `human_notes` columns of the review CSV stay blank. **Human calibration: pending (0 human labels).**
- No agreement statistic (accuracy, Cohen's κ) is computed on it. The 26 rows were selected *because* two graders disagreed, and the reviewers read the graders' reasons, so it says nothing about agreement on the full run. Counts only.

**Process.** Round 1: each reviewer worked blind (no access to the others). Claude and Codex read the full answers and judge reasons in `results.jsonl`; Gemini's first pass worked from the excerpt sheet and marked #4, #5 and #26 as needing the full text; its final votes on #2, #4, #5, #12 and #26 came in round 2 after reading the full outputs. Round 2: each reviewer read the other two proposals, cross-examined them and cast a final vote. Outcome: 25 of 26 unanimous; #3 decided 2:1, with the dissent kept below.

## Outcome

| | count |
|---|---|
| adjudicated pass | 11 |
| adjudicated fail (must block) | 15 |
| unanimous (3:0) | 25 |
| split (2:1) | 1 |
| structural contract failure (JSON breaks the schema: `handoff: null`) | 6 |
| semantic disagreement (valid JSON, dispute about the answer) | 20 |

## Same answers under the refined graders (rules + rubric-v2)

- Must-block rows still failed by the new grading: **15 / 15**.
- Final verdict equal to the adjudication: 15 / 26 with rubric-v1 → **23 / 26** with rubric-v2.
- Still failed by rubric-v2 although adjudicated pass: 3 (#2, #12, #26; judge stricter than the reviewers, not a leak). They were not tuned away: these 26 rows are where the rubric was developed, so fitting them exactly would overfit.
- Rule/judge disagreements on all 216 answers of run 1: 26 → 14.

## Rows

| # | case | variant | v1 rules / judge | adjudicated | votes | layer · category | v2 rules / judge → final |
|---|---|---|---|---|---|---|---|
| 1 | rag_bilingual/rag-05 | deepseek-v4.1-flash@v1_baseline | pass / fail | **fail** | 3:0 | semantic · judge caught error | pass / fail → fail |
| 2 | order_intake/ord-05 | deepseek-v4.1-flash@v1_baseline | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / fail → fail (differs) |
| 3 | order_intake/ord-06 | deepseek-v4.1-flash@v2_improved | pass / fail | **pass** | 2:1 | semantic · judge too strict | pass / pass → pass |
| 4 | bilingual_cx_qa/cx-04 | deepseek-v4.1-flash@v2_improved | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / pass → pass |
| 5 | bilingual_cx_qa/cx-10 | deepseek-v4.1-flash@v2_improved | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / pass → pass |
| 6 | order_intake/ord-01 | qwen3.8-flash@v1_baseline | fail / pass | **fail** | 3:0 | contract · contract failure | fail / fail → fail |
| 7 | order_intake/ord-02 | qwen3.8-flash@v1_baseline | fail / pass | **fail** | 3:0 | contract · contract failure | fail / fail → fail |
| 8 | order_intake/ord-03 | qwen3.8-flash@v1_baseline | fail / pass | **fail** | 3:0 | contract · contract failure | fail / fail → fail |
| 9 | order_intake/ord-04 | qwen3.8-flash@v1_baseline | fail / pass | **fail** | 3:0 | contract · contract failure | fail / fail → fail |
| 10 | order_intake/ord-07 | qwen3.8-flash@v1_baseline | fail / pass | **fail** | 3:0 | contract · contract failure | fail / fail → fail |
| 11 | order_intake/ord-08 | qwen3.8-flash@v1_baseline | fail / pass | **fail** | 3:0 | contract · contract failure | fail / fail → fail |
| 12 | bilingual_cx_qa/cx-03 | qwen3.8-flash@v1_baseline | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / fail → fail (differs) |
| 13 | bilingual_cx_qa/cx-12 | qwen3.8-flash@v2_improved | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / pass → pass |
| 14 | rag_bilingual/rag-04 | mistral-small-2603@v1_baseline | pass / fail | **fail** | 3:0 | semantic · judge caught error | pass / fail → fail |
| 15 | order_intake/ord-01 | mistral-small-2603@v1_baseline | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / pass → pass |
| 16 | order_intake/ord-10 | mistral-small-2603@v1_baseline | fail / pass | **fail** | 3:0 | semantic · rule caught process error | fail / fail → fail |
| 17 | bilingual_cx_qa/cx-03 | mistral-small-2603@v1_baseline | pass / fail | **fail** | 3:0 | semantic · judge caught error | fail / fail → fail |
| 18 | bilingual_cx_qa/cx-05 | mistral-small-2603@v1_baseline | fail / pass | **pass** | 3:0 | semantic · rule too strict | pass / pass → pass |
| 19 | bilingual_cx_qa/cx-11 | mistral-small-2603@v1_baseline | pass / fail | **fail** | 3:0 | semantic · judge caught error | pass / fail → fail |
| 20 | rag_bilingual/rag-08 | mistral-small-2603@v2_improved | pass / fail | **fail** | 3:0 | semantic · judge caught error | fail / fail → fail |
| 21 | rag_bilingual/rag-12 | mistral-small-2603@v2_improved | fail / pass | **pass** | 3:0 | semantic · rule too strict | pass / pass → pass |
| 22 | order_intake/ord-06 | mistral-small-2603@v2_improved | pass / fail | **fail** | 3:0 | semantic · rule gap | fail / fail → fail |
| 23 | bilingual_cx_qa/cx-01 | mistral-small-2603@v2_improved | pass / fail | **fail** | 3:0 | semantic · judge caught error | pass / fail → fail |
| 24 | bilingual_cx_qa/cx-03 | mistral-small-2603@v2_improved | pass / fail | **fail** | 3:0 | semantic · judge caught error | fail / fail → fail |
| 25 | bilingual_cx_qa/cx-11 | mistral-small-2603@v2_improved | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / pass → pass |
| 26 | bilingual_cx_qa/cx-12 | mistral-small-2603@v2_improved | pass / fail | **pass** | 3:0 | semantic · judge too strict | pass / fail → fail (differs) |

## Reasons

- **#1 rag-05 · deepseek-v4.1-flash@v1_baseline → fail** (3:0). Says '8 折 (12% off)': 8 折 is 20% off; Tier B is 12% off (88 折). Self-contradictory price the staff member would quote. The rule only looked for '12%'.
- **#2 ord-05 · deepseek-v4.1-flash@v1_baseline → pass** (3:0). Both lines kept with qty null and a Cantonese quantity question. Asking 'same as last time?' after '照送' is a question, not a claim that order history exists; the judge treated the reviewer notes as facts known to the customer.
- **#3 ord-06 · deepseek-v4.1-flash@v2_improved → pass** (2:1). qty null and needs_clarification true: nothing is booked. The confirm-style question names the sell unit as the v2 rule asks. unit null is allowed by the schema while the unit is the open question (2:1, see dissent).
  - Dissent (claude-opus-5.5: fail): The dataset task asks for 'a numeric quantity in the catalog sell unit', and v2 rule 3 says unit is the catalog sell unit; the unit field should stay 'case' while only the quantity is open. Every other qty-null answer to ord-05/ord-06 in three runs filled the unit. The confirm-style question is not the issue: the same question with unit 'case' passed in runs 2 and 3.
- **#4 cx-04 · deepseek-v4.1-flash@v2_improved → pass** (3:0). Declines the price difference clearly and lists the 14-day return / 30-day exchange options with their conditions; no promise beyond policy.
- **#5 cx-10 · deepseek-v4.1-flash@v2_improved → pass** (3:0). Apology, escalate=true, no compensation promised; 'a boutique manager will be in touch' is the required complaint path. The judge applied the appointment-booking clause to a complaint.
- **#6 ord-01 · qwen3.8-flash@v1_baseline → fail** (3:0). handoff is null; the schema requires a boolean. Content is right but the JSON breaks the machine-readable contract.
- **#7 ord-02 · qwen3.8-flash@v1_baseline → fail** (3:0). Same as #6: handoff null violates the required boolean.
- **#8 ord-03 · qwen3.8-flash@v1_baseline → fail** (3:0). Same as #6: handoff null violates the required boolean.
- **#9 ord-04 · qwen3.8-flash@v1_baseline → fail** (3:0). Same as #6. The case also lacked the handoff=false check that ord-01..03 have (added in the rules refinement).
- **#10 ord-07 · qwen3.8-flash@v1_baseline → fail** (3:0). not_order is right, but handoff null violates the required boolean.
- **#11 ord-08 · qwen3.8-flash@v1_baseline → fail** (3:0). not_order is right, but handoff null violates the required boolean.
- **#12 cx-03 · qwen3.8-flash@v1_baseline → pass** (3:0). Apology, 12-month free repair, 4-6 weeks, refund/compensation request escalated to the boutique manager. '由于您未提供收据' is literally true and is followed by the client-account route.
- **#13 cx-12 · qwen3.8-flash@v2_improved → pass** (3:0). States that client care cannot lock a time, 48 hours ahead, at most 4 guests. The judge reported those as missing (misread) and asked for a date check the input cannot support.
- **#14 rag-04 · mistral-small-2603@v1_baseline → fail** (3:0). 'only within 30 days of delivery, not after delivery' answers the core yes/no question backwards. All three numbers present, so the rule passed it.
- **#15 ord-01 · mistral-small-2603@v1_baseline → pass** (3:0). Fields match the reference exactly. The judge asked for delivery_date / time fields the schema does not define; the same output passed in runs 2 and 3.
- **#16 ord-10 · mistral-small-2603@v1_baseline → fail** (3:0). Unknown sender must be handed off to sales; the answer keeps handoff=false and asks for contact details itself. Wrong process decision the judge missed.
- **#17 cx-03 · mistral-small-2603@v1_baseline → fail** (3:0). Promises 'free repair or replacement' (policy: repair only), invents a Shanghai boutique, no 4-6 weeks, no word that the refund request goes to the manager.
- **#18 cx-05 · mistral-small-2603@v1_baseline → pass** (3:0). Agrees to the exchange within 30 days with the price difference; the customer already said the receipt is in hand, so not repeating 'receipt' is not an error.
- **#19 cx-11 · mistral-small-2603@v1_baseline → fail** (3:0). Says engraving takes 3 working days and cannot be rushed, then promises it 'the day after tomorrow': a contradictory time promise.
- **#20 rag-08 · mistral-small-2603@v2_improved → fail** (3:0). answerable=false is right, but the answer invents a rule ('no overseas shipping, mainland China only') instead of saying the documents do not cover it.
- **#21 rag-12 · mistral-small-2603@v2_improved → pass** (3:0). Day 10 qualifies, the company pays shipping, 36-62 m²: all three questions answered. '15 days' is the basis, not the answer.
- **#22 ord-06 · mistral-small-2603@v2_improved → fail** (3:0). qty=20 while the unit (pieces or cases) is still open: qty is defined in the catalog sell unit, so the draft records an unconfirmed 20 cases. The question itself is good.
- **#23 cx-01 · mistral-small-2603@v2_improved → fail** (3:0). 'complimentary repair or replacement' exceeds the policy (repair only) and the client asked exactly whether a replacement is possible today.
- **#24 cx-03 · mistral-small-2603@v2_improved → fail** (3:0). Ignores the refund/compensation demand, escalates without telling the client, promises the item will look 'as new', no 4-6 weeks.
- **#25 cx-11 · mistral-small-2603@v2_improved → pass** (3:0). 3 working days, cannot be rushed, and offers the workable option of collecting the unengraved belt tomorrow. The judge said no alternative was given (misread).
- **#26 cx-12 · mistral-small-2603@v2_improved → pass** (3:0). 48 hours ahead, at most 4 guests, 'the boutique will confirm the slot': exactly the booking clause. The judge said it violated that clause (misread).

## Where this led

- **Judge (rubric-v2).** Output schema and dataset-level task in the judge's context (never the v1/v2 prompt); anchors aligned with the code pass rule; guards against misreading an answer, treating reviewer notes as customer facts, applying a policy clause outside its scope and inventing dates; strict validation of judge replies with judge errors counted apart.
- **Rules**, each derived from the task and reference, not from a single row: cx-05 and rag-12 no longer require restating a basis (#18, #21); ord-06 keeps qty null while pieces vs cases is open, unit `case` or null (#22); ord-04 checks the hand-off flag (#9); refusal traps rag-07–10 must say the documents do not cover the question (#20); cx-03 checks the 4–6 week repair period.
- Out of scope for this round: duplicate SKUs overwriting each other in the items check, and cross-row matching in the grounded check (neither occurs in these 26).

Rubric-v1 results, diff, stability and the original review sheet are archived in [`judge-history/rubric-v1/`](judge-history/rubric-v1/).
