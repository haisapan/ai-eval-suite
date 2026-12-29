"""rubric-v2 judge contract, strict judge-reply validation, offline rejudge, flips, failure layers,
full-text review export and the adjudication / refinement report sections. No network, no keys."""

import asyncio
import csv
import json
from pathlib import Path

import httpx
import pytest

from eval_suite.compare import failure_layer, flips, flips_markdown, summarize
from eval_suite.dataset import load_dataset
from eval_suite.graders import grade
from eval_suite.judge import RUBRIC, RUBRIC_VERSION, export_review, judge_messages, parse_judgement
from eval_suite.report import adjudication_section, build_report, refinement_section
from eval_suite.runner import RejudgeError, rejudge_records, run_eval

from test_pipeline import DS, JUDGE_OK, PROMPTS, ScriptedTransport, spec

ROOT = Path(__file__).resolve().parents[1]


def scores(**kw):
    base = {"accuracy": 5, "faithfulness": 5, "bilingual_quality": 5, "completeness": 5}
    return json.dumps({"deductions": [], "scores": {**base, **kw}, "verdict": "pass"})


def test_rubric_states_the_code_pass_rule_and_guards():
    flat = " ".join(RUBRIC.split())
    assert "every dimension >= 3 and accuracy >= 4 and faithfulness >= 4" in flat
    assert "3 or below = a wrong fact" in flat and "4 = shippable as-is" in flat
    for guard in ("re-read the answer", "Do not require fields the schema does not define",
                  "not facts known to the customer", "only to the situation it covers", "no current date"):
        assert guard in flat
    assert RUBRIC_VERSION == "rubric-v2"


def test_judge_sees_schema_and_task_but_never_the_prompt_version():
    case = DS.cases[0]
    user = judge_messages(DS.task, case, "{}", DS.output_schema)[1]["content"]
    assert '"answerable"' in user and DS.task in user and "Reviewer notes" in user
    assert "v1 rules" not in user and "v2 rules" not in user  # the prompt under test stays out


@pytest.mark.parametrize("bad", [True, 4.5, 0, 6, "5", None, float("nan")])
def test_parse_judgement_rejects_non_integer_or_out_of_range(bad):
    text = json.dumps({"scores": {"accuracy": bad, "faithfulness": 5, "bilingual_quality": 5, "completeness": 5},
                       "verdict": "pass"})
    j = parse_judgement(text)
    assert j["judge_error"] is True and j["passed"] is False and j["error"]


def test_parse_judgement_flags_unparseable_and_verdict_mismatch():
    assert parse_judgement("{}")["judge_error"] is True
    ok = parse_judgement(scores())
    assert ok["judge_error"] is False and ok["passed"] and ok["verdict_agrees"] is True
    mismatch = parse_judgement(json.dumps({"scores": json.loads(scores(completeness=3))["scores"], "verdict": "fail"}))
    assert mismatch["passed"] is True and mismatch["verdict_agrees"] is False  # code rule decides, mismatch logged


class JudgeOnly(httpx.AsyncBaseTransport):
    """A judge that answers from a queue; any call that is not a judge call fails the test."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), 0

    async def handle_async_request(self, request):
        body = json.loads(request.content)
        assert body["messages"][0]["content"].startswith("You are a strict evaluator"), "generation call made"
        self.calls += 1
        content = self.replies.pop(0) if self.replies else json.dumps(JUDGE_OK)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5}})


def frozen(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_LLM_KEY", "k")

    async def go():
        async with httpx.AsyncClient(transport=ScriptedTransport()) as client:
            return await run_eval([DS], PROMPTS, [spec("m1")], spec("judge"), tmp_path / "gen", 4, client)
    records, _ = asyncio.run(go())
    return records


def rejudge(records, tmp_path, transport, mode="all"):
    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            return await rejudge_records(records, [DS], spec("judge"), tmp_path / "rj", mode, 4, client)
    return asyncio.run(go())


def test_rejudge_never_generates_keeps_generation_fields_and_records_flips(monkeypatch, tmp_path):
    records = frozen(monkeypatch, tmp_path)
    # the new judge fails q1@v2 on faithfulness; the first reply for one answer is invalid and retried
    transport = JudgeOnly(["{}", scores(), scores(), scores(), scores(faithfulness=3)])
    new, _ = rejudge(records, tmp_path, transport)
    assert transport.calls == 5  # 4 judge calls + 1 retry, zero generation calls
    by_old = {(r["variant"], r["case_id"]): r for r in records}
    for r in new:
        o = by_old[(r["variant"], r["case_id"])]
        assert (r["output"], r["latency_ms"], r["cost_usd"]) == (o["output"], o["latency_ms"], o["cost_usd"])
        assert r["rubric_version"] == "rubric-v2" and r["previous"]["passed"] == o["passed"]
    assert sum(r["judge"]["attempts"] == 2 for r in new) == 1
    assert all(not r["judge"]["judge_error"] for r in new)
    f = flips(records, new)
    assert f["flipped"] == 1 and f["rows"][0]["final"] == "pass→fail" and f["rows"][0]["judge"] == "pass→fail"
    assert "pass→fail" in flips_markdown(f)
    assert records[0].get("previous") is None  # source untouched


def test_rejudge_rules_only_needs_no_judge_and_judge_error_counts_apart(monkeypatch, tmp_path):
    records = frozen(monkeypatch, tmp_path)
    new, _ = asyncio.run(rejudge_records(records, [DS], None, None, "rules"))
    assert [r["judge"] for r in new] == [r["judge"] for r in records]
    with pytest.raises(RejudgeError):
        asyncio.run(rejudge_records(records, [DS], None, None, "all"))
    with pytest.raises(RejudgeError):
        asyncio.run(rejudge_records([{**records[0], "output": None}], [DS], None, None, "rules"))

    broken, _ = rejudge(records, tmp_path, JudgeOnly(["not json"] * 2 + [scores()] * 3))
    s = summarize(broken)
    assert sum(v["judge_errors"] for v in s.values()) == 1
    assert sum(v["failure_layers"]["judge_error"] for v in s.values()) == 1
    err = next(r for r in broken if r["judge"]["judge_error"])
    assert failure_layer(err) == "judge_error" and err["passed"] is False


def test_failure_layers_split_contract_from_semantic():
    base = {"error": None, "det_pass": False, "passed": False, "judge": {"passed": True}}
    assert failure_layer({**base, "checks": [{"name": "schema", "passed": False}]}) == "contract"
    assert failure_layer({**base, "checks": [{"name": "schema", "passed": True}, {"name": "x", "passed": False}]}) == "rules"
    assert failure_layer({**base, "det_pass": True, "judge": {"passed": False}, "checks": []}) == "judge"
    assert failure_layer({**base, "passed": True, "checks": []}) is None


def test_review_export_keeps_full_answer_text(monkeypatch, tmp_path):
    records = frozen(monkeypatch, tmp_path)
    records[0]["output"] = json.dumps({"answer": "长" * 2000, "answerable": True})
    records[0]["det_pass"], records[0]["judge"]["passed"] = False, True  # a disagreement, exported first
    export_review(records, tmp_path / "r.csv", size=4)
    rows = list(csv.DictReader((tmp_path / "r.csv").open(encoding="utf-8-sig")))
    assert rows[0]["answer_full"] == records[0]["output"] and "answer_excerpt" not in rows[0]
    assert all(r["human_verdict"] == "" and r["human_notes"] == "" for r in rows)


def _ord06(qty, unit):
    out = {"intent": "order", "customer_id": "C-2087", "items": [{"sku": "TOF-FIR-24", "qty": qty, "unit": unit}],
           "needs_clarification": True, "clarification_question": "20 pieces or 20 cases of 24?",
           "handoff": False, "handoff_reason": None}
    return json.dumps(out)


def test_dataset_rules_ord06_refusal_and_relaxed_restatements():
    orders = load_dataset(ROOT / "datasets/order_intake.yaml")
    ord06 = next(c for c in orders.cases if c.id == "ord-06")
    ok = lambda text: all(r.passed for r in grade(ord06, orders.output_schema, text)[1])  # noqa: E731
    assert ok(_ord06(None, None)) and ok(_ord06(None, "case"))
    assert not ok(_ord06(20, None)) and not ok(_ord06(None, "piece"))

    rag = load_dataset(ROOT / "datasets/rag_bilingual.yaml")
    trap = next(c for c in rag.cases if c.id == "rag-08")
    refusal = lambda a: grade(trap, rag.output_schema, json.dumps(  # noqa: E731
        {"answer": a, "citations": [], "answerable": False}))[1]
    assert all(r.passed for r in refusal("知识库未涵盖新加坡等海外配送的运费和时效。"))
    assert not all(r.passed for r in refusal("AH-900 不支持海外配送，仅限中国大陆地区销售。"))

    rag12 = next(c for c in rag.cases if c.id == "rag-12")
    answer = {"answer": "可以换货，往返运费由公司承担；适用 36–62 m²。", "citations": ["KB-RET-01", "KB-PRD-07"],
              "answerable": True}
    assert all(r.passed for r in grade(rag12, rag.output_schema, json.dumps(answer, ensure_ascii=False))[1])


def test_adjudication_and_refinement_sections(monkeypatch, tmp_path):
    before = frozen(monkeypatch, tmp_path)
    after, _ = rejudge(before, tmp_path, JudgeOnly([scores()] * 4))
    adj = [{"n": 1, "dataset": "kb", "case_id": "q2", "variant": "m1@v1", "final": "fail", "vote_split": "3:0",
            "layer": "semantic", "category": "judge_caught_error", "reason": "r", "dissent": None,
            "human_reviewed": False, "reference_source": "3_model_adjudication"}]
    a = adjudication_section(adj, before, after)
    assert a["must_block"] == 1 and a["must_block_held"] == 1 and a["human_reviewed"] == 0
    ref = refinement_section(before, after, {"rejudge": {"rubric_version": "rubric-v2"}})
    assert ref["variants"]["m1@v2"]["after"]["judge_errors"] == 0
    html = build_report(after, {}, [("m1@v1", "m1@v2")], adjudication=a, refinement=ref)
    assert "Multi-model Disagreement Adjudication (no human labels)" in html
    assert "Grader &amp; Rubric v1→v2 Refinement" in html and "pending (0 human labels)" in html
    lower = html.lower()
    assert "human-verified" not in lower and "not human calibration" in lower
    for word in ("demo", "fake", "mock"):
        assert word not in lower
