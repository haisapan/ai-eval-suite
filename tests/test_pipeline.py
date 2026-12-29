"""Runner, providers, judge, diff/gate and report, end to end without network or keys."""

import asyncio
import csv
import json

import httpx
import pytest

from eval_suite.compare import diff, gate, percentile, summarize
from eval_suite.dataset import Case, Dataset
from eval_suite.judge import export_review, judge_pass
from eval_suite.providers import Anthropic, Gemini, MissingCredential, ModelSpec, OpenAICompatible
from eval_suite.report import build_report
from eval_suite.runner import PromptVersion, run_eval

SCHEMA = {"type": "object", "required": ["answer", "answerable"],
          "properties": {"answer": {"type": "string"}, "answerable": {"type": "boolean"}}}
DS = Dataset("kb", "answer from docs", SCHEMA, [
    Case("q1", "kb", "lookup", "en", {"question": "window?"},
         [{"type": "contains", "field": "answer", "all": ["7 days"]}]),
    Case("q2", "kb", "trap", "en", {"question": "overseas?"},
         [{"type": "equals", "field": "answerable", "value": False, "critical": True}]),
])
PROMPTS = [PromptVersion(v, "", False, {"kb": {"system": f"{v} rules", "user": "{{question}}"}})
           for v in ("v1", "v2")]
JUDGE_OK = {"deductions": [], "scores": {"accuracy": 5, "faithfulness": 5, "bilingual_quality": 4, "completeness": 5},
            "verdict": "pass"}


class ScriptedTransport(httpx.AsyncBaseTransport):
    """Answers chat-completion calls from a script keyed on (system prompt, user text)."""

    def __init__(self):
        self.calls = 0

    async def handle_async_request(self, request):
        self.calls += 1
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][-1]["content"]
        if system.startswith("You are a strict evaluator"):
            content = json.dumps(JUDGE_OK)
        elif user == "window?":
            content = json.dumps({"answer": f"Within 7 days ({system[:2]}).", "answerable": True})
        else:  # the trap: v1 guesses, v2 refuses
            content = json.dumps({"answer": "Not covered.", "answerable": system.startswith("v1")})
        data = {"choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
        return httpx.Response(200, json=data)


def spec(model_id):
    return ModelSpec(model_id, "openai_compatible", model_id, "TEST_LLM_KEY", "https://llm.internal/v1", 1.0, 2.0)


def run(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("TEST_LLM_KEY", "k")

    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            return await run_eval([DS], PROMPTS, [spec("m1")], spec("judge"), tmp_path / "cache", 4, client)
    return asyncio.run(go())


def test_runner_grades_judges_and_resumes_from_cache(monkeypatch, tmp_path):
    transport = ScriptedTransport()
    records, meta = run(monkeypatch, tmp_path, transport)
    assert transport.calls == 8  # 2 prompts x 2 cases, each answer + judge
    by = {(r["variant"], r["case_id"]): r for r in records}
    assert by[("m1@v1", "q2")]["passed"] is False and by[("m1@v2", "q2")]["passed"] is True
    assert by[("m1@v1", "q1")]["cost_usd"] == pytest.approx((100 * 1.0 + 20 * 2.0) / 1e6)
    assert meta["judge"]["id"] == "judge"

    again = ScriptedTransport()
    records2, _ = run(monkeypatch, tmp_path, again)
    assert again.calls == 0 and all(r["cached"] for r in records2)


def test_diff_gate_and_report(monkeypatch, tmp_path):
    records, meta = run(monkeypatch, tmp_path, ScriptedTransport())
    d = diff(records, "m1@v1", "m1@v2")
    assert d["counts"] == {"unchanged_pass": 1, "fixed": 1}
    assert gate(d, min_pass_rate=0.9) == []
    backwards = diff(records, "m1@v2", "m1@v1")
    reasons = gate(backwards, min_pass_rate=0.9)
    assert any("critical regressions: q2" in r for r in reasons) and any("below" in r for r in reasons)

    html = build_report(records, meta, [("m1@v1", "m1@v2")])
    assert html.startswith("<!doctype html>") and "m1@v2" in html and "<script" in html
    assert "</script><" not in json.dumps(records)  # data is embedded safely
    for word in ("demo", "fake", "mock"):
        assert word not in html.lower()


def test_review_sample_puts_disagreements_first(monkeypatch, tmp_path):
    records, _ = run(monkeypatch, tmp_path, ScriptedTransport())
    n = export_review(records, tmp_path / "review.csv", size=2)
    rows = list(csv.DictReader((tmp_path / "review.csv").open(encoding="utf-8-sig")))
    assert n == 2 and rows[0]["case_id"] == "q2" and rows[0]["deterministic_pass"] == "False"
    assert rows[0]["human_verdict"] == ""


def test_judge_pass_rule():
    assert judge_pass({"accuracy": 4, "faithfulness": 4, "bilingual_quality": 3, "completeness": 3})
    assert not judge_pass({"accuracy": 5, "faithfulness": 3, "bilingual_quality": 5, "completeness": 5})
    assert not judge_pass({"accuracy": 5, "faithfulness": 5, "bilingual_quality": 2, "completeness": 5})
    assert not judge_pass({"accuracy": 5})


def test_percentile_nearest_rank():
    assert percentile([], 50) is None
    assert percentile([10, 20, 30, 40], 50) == 20
    assert percentile(list(range(1, 101)), 95) == 95


def test_providers_build_vendor_requests_without_leaking_key(monkeypatch):
    monkeypatch.setenv("K", "secret-value")
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    client = httpx.AsyncClient()
    url, headers, body = OpenAICompatible(ModelSpec("a", "openai_compatible", "gpt", "K",
                                                    "https://openrouter.ai/api/v1"), client).request(msgs, True)
    assert url.endswith("/chat/completions") and body["response_format"] == {"type": "json_object"}
    assert body["usage"] == {"include": True} and "secret-value" not in json.dumps(body)

    url, headers, body = Anthropic(ModelSpec("b", "anthropic", "claude", "K"), client).request(msgs, False)
    assert url == "https://api.anthropic.com/v1/messages" and headers["x-api-key"] == "secret-value"
    assert body["system"] == "sys" and body["messages"] == [{"role": "user", "content": "hi"}]

    g = Gemini(ModelSpec("c", "gemini", "gemini-x", "K", params={"max_tokens": 50}), client)
    url, headers, body = g.request(msgs, True)
    assert url.endswith("/models/gemini-x:generateContent") and "key=" not in url
    assert body["generationConfig"] == {"maxOutputTokens": 50, "responseMimeType": "application/json"}
    assert g.parse({"candidates": [{"content": {"parts": [{"text": "ok"}]}}],
                    "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 1}}) == ("ok", 3, 1, None)

    monkeypatch.delenv("K")
    with pytest.raises(MissingCredential, match="K is not set"):
        OpenAICompatible(ModelSpec("a", "openai_compatible", "gpt", "K"), client)


def test_summary_counts_errors_as_critical():
    rec = {"variant": "m@v", "model": "m", "prompt_version": "v", "dataset": "kb", "case_id": "q",
           "latency_ms": None, "judge": None, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0,
           "error": "HTTP 500", "checks": [], "det_pass": False, "passed": False}
    s = summarize([rec])["m@v"]
    assert s["errors"] == 1 and s["critical_failures"] == 1 and s["p50_ms"] is None


def test_report_renders_stability_live_and_calibration_sections(monkeypatch, tmp_path):
    from eval_suite.compare import stability
    from eval_suite.report import live_section

    records, meta = run(monkeypatch, tmp_path, ScriptedTransport())
    live = [{**records[0], "category": "refusal_trap", "passed": False, "output": json.dumps({"answer": "x" * 5000, "citations": []}),
             "checks": [{"name": "grounded:quotes", "passed": True, "critical": False, "detail": "2/3 quotes found"}]}]
    section = live_section(live, {}, [DS], {"kb": {"base_url": "https://kb.example.org", "ask_path": "/x"}},
                           [("pass1", live)])
    assert section["kpis"]["quotes_grounded"] == [2, 3] and section["kpis"]["refusals_passed"] == [0, 1]
    assert json.loads(section["records"][0]["output"])["answer"] == "x" * 5000  # never truncated
    assert section["targets"] == {"kb": {"base_url": "https://kb.example.org"}}
    assert [h["label"] for h in section["judge_history"]] == ["pass1", "current (rubric-v2)"]
    calibration = {"rows": 2, "reviewed": 0, "unsure": 0, "blank": 2, "source": "r.csv"}
    html = build_report(records, meta, [("m1@v1", "m1@v2")], stability=stability({"a": records, "b": records}),
                        live=section, calibration=calibration)
    for key in ('"stability": {"runs": ["a", "b"]', '"quotes_grounded": [2, 3]', '"blank": 2'):
        assert key in html
    for word in ("demo", "fake", "mock"):
        assert word not in html.lower()
