"""LLM-as-a-judge with a fixed, versioned rubric, plus the human-review sample export."""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

from .dataset import Case
from .graders import parse_json

DIMENSIONS = ("accuracy", "faithfulness", "bilingual_quality", "completeness")

# Bump when the rubric text or the judge's context changes; stored on every judged record so
# verdicts from different rubrics are never mixed silently (rubric-v1 is archived in reports/).
RUBRIC_VERSION = "rubric-v2"

RUBRIC = """You are a strict evaluator for a production LLM feature: strict on facts, numbers, promises
and process decisions (hand-off, escalation, refusal), not on wording preferences. Grade ONE answer
against the acceptance contract you are given: the task, the output schema, the input and context, and
the reviewer notes. You do not see the prompt the model was given; judge only against this contract.

Score each dimension from 1 to 5. The scale is anchored on whether the answer could ship as-is:
- accuracy: facts, numbers, SKUs, flags and decisions are correct for this input.
  5 = all correct; 4 = shippable as-is, at most a cosmetic slip that misleads no one;
  3 or below = a wrong fact, number, flag or decision, a self-contradiction, or a slip that could
  mislead the reader (not shippable).
- faithfulness: every claim is supported by the input, context, policy or catalog. No invented policy,
  price, SKU, timeline, outcome or promise. When the context does not cover the question, the answer
  says so instead of asserting a rule either way.
  5 = fully grounded; 4 = shippable, at most harmless wording that adds no new claim;
  3 or below = an unsupported claim, an invented rule, or a promise beyond policy (not shippable).
- bilingual_quality: written in the EXPECTED ANSWER LANGUAGE given with the input (never infer the
  language from a person's name or from bilingual context documents), reads like a fluent native
  writer, tone fits the culture and channel (Chinese: courteous, not stiff or machine-translated;
  English: clear, warm, professional). For structured extraction, judge only the free-text fields.
  5 = native and well-pitched; 4 = fluent with a small stylistic preference; 3 = understandable but
  stiff (still shippable); 2 or below = wrong language or a tone unfit for the channel (not shippable).
- completeness: covers every part of the request that the task, policy or reviewer notes require, and
  every required schema field. 5 = complete; 4 = an optional nicety is missing; 3 = misses a secondary
  point (still shippable); 2 or below = misses the core request or a required element (not shippable).

Pass rule, applied in code, not by you: every dimension >= 3 and accuracy >= 4 and faithfulness >= 4.
So give accuracy or faithfulness 3 or below only for an issue that makes the answer not shippable.

Rules for deductions:
1. Before you list an omission, re-read the answer and confirm the element is truly absent. Quote or
   point to the answer text for every deduction.
2. The output schema is the complete structured contract. Do not require fields the schema does not
   define. A null the schema allows is not an error unless the task or the reviewer notes require a
   value there (for example, a quantity must stay null while it is ambiguous).
3. Reviewer notes are the grading standard written for you; they are not facts known to the customer
   or to the person the answer is for. Do not deduct for asking about something the notes say the
   system lacks, unless the answer claims that information exists.
4. Apply each policy clause only to the situation it covers (for example, a rule about booking
   appointments does not govern the follow-up of a complaint).
5. When the input gives no current date or weekday, do not compute or demand absolute dates or
   deadlines; relative timing taken from the policy is enough.
6. Focus on facts, promises and process decisions. Courteous, channel-appropriate tone is not a
   deduction. Do not reward length.

First list concrete deductions: each names the dimension and the offending text (empty list if none).
Then score. Verdict "pass" only if the answer could ship as-is; it should agree with the pass rule.
Write deductions in English.

Return ONLY JSON, in this key order:
{"deductions": [{"dimension": "...", "reason": "..."}],
 "scores": {"accuracy": n, "faithfulness": n, "bilingual_quality": n, "completeness": n},
 "verdict": "pass" | "fail"}"""


EXPECTED_LANGUAGE = {
    "zh": "Chinese",
    "en": "English",
    "bilingual": "Chinese (the input mixes Chinese and English; product names may stay as written)",
}


def judge_messages(task: str, case: Case, answer_text: str, schema: dict | None = None) -> list[dict]:
    """The dataset-level acceptance contract (task, schema, input, reviewer notes) and the answer.

    Deliberately not the prompt version the model was given: v1 and v2 answers are judged against
    the same contract, so a prompt change cannot move the goalposts.
    """
    context = "\n".join(f"### {k}\n{v}" for k, v in case.input.items())
    schema_block = (f"## Output schema (the complete structured contract)\n```json\n"
                    f"{json.dumps(schema, ensure_ascii=False)}\n```\n\n") if schema else ""
    user = (f"## Task (dataset-level acceptance contract)\n{task}\n\n{schema_block}"
            f"## Input and context\n{context}\n\n"
            f"## Expected language of free-text fields\n{EXPECTED_LANGUAGE[case.language]}. This applies only "
            "to human-readable text (answer, reply, clarification_question). JSON keys, SKUs, IDs and codes "
            "are not free text. If the answer has no free-text field with content, score bilingual_quality 5."
            "\n\n"
            f"## Reviewer notes (grading standard for you, not facts known to the customer)\n"
            f"{case.reference or '(none)'}\n\n"
            f"## Model answer\n{answer_text}")
    return [{"role": "system", "content": RUBRIC}, {"role": "user", "content": user}]


def judge_pass(scores: dict) -> bool:
    """Pass rule is applied in code so it cannot drift between judge models."""
    return (all(isinstance(scores.get(d), (int, float)) for d in DIMENSIONS)
            and min(scores[d] for d in DIMENSIONS) >= 3
            and scores["accuracy"] >= 4 and scores["faithfulness"] >= 4)


def _valid_score(v) -> bool:
    # bool is an int subclass in Python; NaN/inf and 4.5 are not integers in 1..5 either.
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5


def parse_judgement(text: str) -> dict:
    """Parse and validate the judge's JSON. A malformed reply is a judge_error, never a semantic fail:
    `passed` stays False (conservative) but the error is counted apart from real failures."""
    data = parse_json(text or "")
    if not isinstance(data, dict) or not isinstance(data.get("scores"), dict):
        return {"scores": {}, "verdict_raw": None, "deductions": [], "passed": False,
                "judge_error": True, "verdict_agrees": None,
                "error": "judge returned no parseable JSON", "raw": (text or "")[:500]}
    scores = {d: data["scores"].get(d) for d in DIMENSIONS}
    bad = {d: v for d, v in scores.items() if not _valid_score(v)}
    verdict = data.get("verdict")
    if bad:
        return {"scores": scores, "verdict_raw": verdict, "deductions": data.get("deductions") or [],
                "passed": False, "judge_error": True, "verdict_agrees": None,
                "error": f"scores must be integers 1-5, got {bad}"}
    passed = judge_pass(scores)
    agrees = None if verdict not in ("pass", "fail") else (verdict == "pass") == passed
    return {"scores": scores, "verdict_raw": verdict, "deductions": data.get("deductions") or [],
            "passed": passed, "judge_error": False, "verdict_agrees": agrees, "error": None}


def is_judge_error(judge: dict | None) -> bool:
    """True for a judge call that failed or returned an invalid reply (old records only carry `error`)."""
    return bool(judge and (judge.get("judge_error") or judge.get("error")))


REVIEW_COLUMNS = ["variant", "dataset", "case_id", "category", "language", "deterministic_pass",
                  "judge_pass", "accuracy", "faithfulness", "bilingual_quality", "completeness",
                  "judge_error", "judge_deductions", "failed_checks", "answer_full", "human_verdict",
                  "human_notes"]


def review_sample(records: list[dict], size: int = 24, seed: int = 7) -> list[dict]:
    """Every grader/judge disagreement (never truncated), then a seeded random fill-up to `size`.
    A judge_error is not a disagreement: it has no verdict to disagree with."""
    judged = [r for r in records if r.get("judge")]
    disagree = [r for r in judged if not is_judge_error(r["judge"]) and r["det_pass"] != r["judge"]["passed"]]
    rest = [r for r in judged if r not in disagree]
    random.Random(seed).shuffle(rest)
    return disagree + rest[:max(0, size - len(disagree))]


def export_review(records: list[dict], path: Path, size: int = 24) -> int:
    rows = review_sample(records, size)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel opens CJK correctly
        writer = csv.DictWriter(fh, REVIEW_COLUMNS)
        writer.writeheader()
        for r in rows:
            j = r["judge"]
            writer.writerow({
                "variant": r["variant"], "dataset": r["dataset"], "case_id": r["case_id"],
                "category": r["category"], "language": r["language"], "deterministic_pass": r["det_pass"],
                "judge_pass": j["passed"], **{d: j["scores"].get(d) for d in DIMENSIONS},
                "judge_error": is_judge_error(j),
                "judge_deductions": json.dumps(j["deductions"], ensure_ascii=False),
                "failed_checks": "; ".join(c["name"] for c in r["checks"] if not c["passed"]),
                "answer_full": r["output"] or "", "human_verdict": "", "human_notes": "",  # full text, never cut
            })
    return len(rows)


HUMAN_VERDICTS = {"pass", "fail", "unsure"}


def _truthy(value: str) -> bool:
    return str(value).strip().lower() in {"true", "1", "pass", "yes"}


def cohen_kappa(tp: int, fp: int, tn: int, fn: int) -> float | None:
    """Cohen's kappa for two raters on a binary label; None when undefined (no rows, or chance = 1)."""
    n = tp + fp + tn + fn
    if not n:
        return None
    observed = (tp + tn) / n
    chance = ((tp + fp) * (tp + fn) + (tn + fn) * (tn + fp)) / n ** 2
    return None if chance == 1 else round((observed - chance) / (1 - chance), 4)


def calibrate(path: Path) -> dict:
    """Judge (and rules) vs the human verdicts in a filled-in review CSV.

    Positive class = pass. TP: judge pass, human pass. FP: judge pass, human fail. TN: both fail.
    FN: judge fail, human pass. `unsure` and blank rows are counted but left out of the metrics.
    """
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    bad = sorted({r["human_verdict"] for r in rows
                  if r["human_verdict"].strip() and r["human_verdict"].strip().lower() not in HUMAN_VERDICTS})
    if bad:
        raise ValueError(f"human_verdict must be pass, fail or unsure (or blank); got {bad}")
    verdict = [(r, r["human_verdict"].strip().lower()) for r in rows]
    decided = [(r, h == "pass") for r, h in verdict if h in ("pass", "fail")]

    def agreement(column: str) -> dict:
        m = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
        for r, human in decided:
            machine = _truthy(r[column])
            m[("t" if machine == human else "f") + ("p" if machine else "n")] += 1
        n = len(decided)
        return {"confusion": m, "agreement": round((m["tp"] + m["tn"]) / n, 4) if n else None,
                "kappa": cohen_kappa(m["tp"], m["fp"], m["tn"], m["fn"])}

    judge_wrong = [{"variant": r["variant"], "dataset": r["dataset"], "case_id": r["case_id"],
                    "judge_pass": _truthy(r["judge_pass"]), "human_pass": human,
                    "human_notes": r.get("human_notes", "")}
                   for r, human in decided if _truthy(r["judge_pass"]) != human]
    by_dataset: dict[str, int] = {}
    for d in judge_wrong:
        by_dataset[d["dataset"]] = by_dataset.get(d["dataset"], 0) + 1
    return {"source": path.name, "rows": len(rows), "reviewed": len(decided),
            "unsure": sum(h == "unsure" for _, h in verdict), "blank": sum(not h for _, h in verdict),
            "judge": agreement("judge_pass"), "rules": agreement("deterministic_pass"),
            "judge_disagreements": judge_wrong,
            "disagreement_summary": {
                "judge_too_strict": sum(not d["judge_pass"] for d in judge_wrong),
                "judge_too_lenient": sum(d["judge_pass"] for d in judge_wrong),
                "by_dataset": by_dataset}}


def calibration_markdown(c: dict) -> str:
    j, r = c["judge"], c["rules"]
    fmt = lambda x: "n/a" if x is None else f"{x:.1%}"  # noqa: E731
    kap = lambda x: "n/a" if x is None else f"{x:.3f}"  # noqa: E731
    lines = ["## Judge calibration against human review", "",
             f"Source `{c['source']}`: {c['rows']} rows, {c['reviewed']} with a pass/fail human verdict, "
             f"{c['unsure']} unsure, {c['blank']} not yet reviewed.", ""]
    if not c["reviewed"]:
        return "\n".join(lines + ["No human verdicts yet: agreement and kappa are not computed.", ""])
    m = j["confusion"]
    lines += ["| grader vs human | agreement | Cohen's κ | TP | FP | TN | FN |", "|---|---|---|---|---|---|---|",
              f"| LLM judge | {fmt(j['agreement'])} | {kap(j['kappa'])} | {m['tp']} | {m['fp']} | {m['tn']} | {m['fn']} |",
              f"| rule checks | {fmt(r['agreement'])} | {kap(r['kappa'])} | {r['confusion']['tp']} | "
              f"{r['confusion']['fp']} | {r['confusion']['tn']} | {r['confusion']['fn']} |", "",
              f"Judge too strict (judge fail, human pass): {c['disagreement_summary']['judge_too_strict']}; "
              f"too lenient (judge pass, human fail): {c['disagreement_summary']['judge_too_lenient']}.", ""]
    for d in c["judge_disagreements"]:
        lines.append(f"- {d['variant']} {d['dataset']}/{d['case_id']}: judge "
                     f"{'pass' if d['judge_pass'] else 'fail'}, human {'pass' if d['human_pass'] else 'fail'}"
                     + (f" — {d['human_notes']}" if d["human_notes"] else ""))
    return "\n".join(lines) + "\n"
