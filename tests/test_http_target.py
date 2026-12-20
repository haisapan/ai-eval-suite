"""HttpTarget: whitelist, black-box request, polling, citations, timeout, size cap, errors (no network)."""

import asyncio
import json

import httpx
import pytest

from eval_suite.dataset import Case
from eval_suite.graders import grade
from eval_suite.providers import HttpTarget, ModelSpec, ProviderError, resolve

TARGET = {
    "base_url": "https://kb.example.org", "session_path": "/api/me", "ask_path": "/api/conversations",
    "ask_body": {"solutionId": "kb-qa-fast"}, "question_field": "text", "id_path": "conversationId",
    "poll_path": "/api/conversations/{id}?afterSeq=1000000", "poll_interval_s": 0,
    "done_path": "rounds.-1.finishedAt", "status_path": "rounds.-1.receipt.status", "ok_status": "done",
    "answer_path": "rounds.-1.receipt.answer", "citations_path": "rounds.-1.sources[].title",
    "quotes_path": "rounds.-1.receipt.citations[].quote", "input_tokens_path": "rounds.-1.usage.inputTokens",
    "output_tokens_path": "rounds.-1.usage.outputTokens", "timeout_s": 5,
}
MESSAGES = [{"role": "system", "content": "SECRET RUBRIC"}, {"role": "user", "content": "退货要几天？"}]
DONE = {"state": "idle", "rounds": [{"finishedAt": "2026-12-20T00:00:00Z", "usage": {"inputTokens": 900, "outputTokens": 80},
                                    "receipt": {"status": "done", "answer": "签收后 15 天内。[c1]",
                                                "citations": [{"id": "c1", "quote": "15 天内提交订单号"}]},
                                    "sources": [{"documentId": "d1", "title": "01-退换货政策.md", "count": 1},
                                                {"documentId": "d2", "title": None, "count": 1}]}]}


class Site(httpx.AsyncBaseTransport):
    """A scripted knowledge-base site: session cookie, ask, then `polls_before_done` running polls."""

    def __init__(self, polls_before_done=1, final=DONE, ask_status=201, delay=0.0, pad=0):
        self.requests, self.polls_left, self.final = [], polls_before_done, final
        self.ask_status, self.delay, self.pad = ask_status, delay, pad

    async def handle_async_request(self, request):
        self.requests.append(request)
        await asyncio.sleep(self.delay)
        path = request.url.path
        if path == "/api/me":
            return httpx.Response(200, json={"sandbox": {"remaining": 10}}, headers={"set-cookie": "kb_visitor=v1; Path=/"})
        if path == "/api/conversations":
            return httpx.Response(self.ask_status, json={"conversationId": "c-1"})
        if self.polls_left:
            self.polls_left -= 1
            return httpx.Response(200, json={"state": "running", "rounds": []})
        return httpx.Response(200, json={**self.final, "padding": "x" * self.pad})


def target(transport, **overrides):
    spec = ModelSpec.from_dict({"id": "kb-live", "provider": "http_target", "target": "kb"},
                               {"kb": {**TARGET, **overrides}})
    return HttpTarget(spec, httpx.AsyncClient(transport=transport))


def test_whitelist_only_target_ids_never_urls():
    with pytest.raises(ValueError, match="not in the targets whitelist"):
        ModelSpec.from_dict({"id": "x", "provider": "http_target", "target": "other"}, {"kb": TARGET})
    with pytest.raises(ValueError, match="not a URL"):
        ModelSpec.from_dict({"id": "x", "provider": "http_target", "target": "kb",
                             "base_url": "https://evil.example"}, {"kb": TARGET})
    for bad in ({"base_url": "http://kb.example.org"}, {"base_url": "https://kb.example.org/x"},
                {"ask_path": "https://evil.example/api"}, {"poll_path": "//evil.example/{id}"}):
        with pytest.raises(ValueError):
            target(Site(), **bad)


def test_sends_only_the_question_polls_and_parses_citations():
    site = Site(polls_before_done=2)
    c = asyncio.run(target(site).complete(MESSAGES))
    paths = [r.url.path for r in site.requests]
    assert paths == ["/api/me", "/api/conversations"] + ["/api/conversations/c-1"] * 3
    ask = json.loads(site.requests[1].content)
    assert ask == {"solutionId": "kb-qa-fast", "text": "退货要几天？"}  # no system prompt, expected or checks
    assert "kb_visitor=v1" in site.requests[1].headers["cookie"]
    assert site.requests[1].headers["origin"] == "https://kb.example.org"
    out = json.loads(c.text)
    assert out == {"answer": "签收后 15 天内。[c1]", "citations": ["01-退换货政策.md"], "quotes": ["15 天内提交订单号"]}
    assert (c.input_tokens, c.output_tokens, c.cost_usd) == (900, 80, 0.0) and c.latency_ms >= 0


def test_endpoint_citations_are_graded_against_the_corpus():
    out = asyncio.run(target(Site(polls_before_done=0)).complete(MESSAGES)).text
    schema = {"type": "object", "required": ["answer", "citations"]}
    corpus = ["01-退换货政策.md", "returns-policy.md"]
    ok = Case("q", "kb_live", "policy", "zh", {}, [
        {"type": "citations", "field": "citations", "allowed": corpus, "require": [["returns-policy.md", "01-退换货政策.md"]]}])
    assert all(r.passed for r in grade(ok, schema, out)[1])
    invented = Case("q", "kb_live", "policy", "zh", {}, [
        {"type": "citations", "field": "citations", "allowed": ["returns-policy.md"]}])
    assert "invented ['01-退换货政策.md']" in grade(invented, schema, out)[1][1].detail


def test_errors_are_provider_errors_not_crashes():
    with pytest.raises(ProviderError, match="HTTP 429"):
        asyncio.run(target(Site(ask_status=429)).complete(MESSAGES))
    with pytest.raises(ProviderError, match="no answer within 0.05s"):
        asyncio.run(target(Site(polls_before_done=1000), timeout_s=0.05).complete(MESSAGES))
    with pytest.raises(ProviderError, match="exceeds 2048 bytes"):
        asyncio.run(target(Site(polls_before_done=0, pad=5000), max_response_bytes=2048).complete(MESSAGES))
    failed = {"rounds": [{"finishedAt": "t", "receipt": {"status": "failed", "answer": ""}, "sources": []}]}
    with pytest.raises(ProviderError, match="status 'failed'"):
        asyncio.run(target(Site(polls_before_done=0, final=failed)).complete(MESSAGES))


def test_default_limits_and_resolve_paths():
    t2 = HttpTarget(ModelSpec.from_dict({"id": "k", "provider": "http_target", "target": "kb"},
                                        {"kb": {k: v for k, v in TARGET.items() if k != "timeout_s"}}),
                    httpx.AsyncClient())
    assert t2.timeout_s == 30.0 and t2.max_bytes == 64 * 1024
    assert resolve({"a": [{"b": 1}, {"b": 2}]}, "a.-1.b") == 2
    assert resolve({"a": [{"b": 1}, {"b": 2}]}, "a[].b") == [1, 2]
    assert resolve({"a": []}, "a.-1.b") is None
