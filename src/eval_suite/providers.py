"""LLM providers behind one async `complete()` call.

Supported wire formats: OpenAI-compatible chat completions (OpenAI, OpenRouter,
DeepSeek, DashScope, vLLM ...), Anthropic Messages, and Gemini generateContent.
Keys come only from the environment variable named by `api_key_env`; they are
never logged, cached or written to results.

`HttpTarget` is different: it tests a whole deployed system (retrieval + generation)
as a black box. It only sends the user's question to an endpoint picked by id from
the config's `targets` whitelist, and returns the system's answer and citations.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass, field

import httpx

RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


@dataclass
class ModelSpec:
    id: str                       # label used in reports, e.g. "gpt-4o-mini"
    provider: str                 # openai_compatible | anthropic | gemini
    model: str                    # provider model name
    api_key_env: str
    base_url: str = ""
    price_in: float = 0.0         # USD per 1M input tokens
    price_out: float = 0.0        # USD per 1M output tokens
    params: dict = field(default_factory=dict)  # temperature, max_tokens ...
    target: dict = field(default_factory=dict)  # http_target only: the whitelisted endpoint config

    @classmethod
    def from_dict(cls, d: dict, targets: dict | None = None) -> "ModelSpec":
        if d["provider"] == "http_target":
            return cls.http_target(d, targets or {})
        price = d.get("price_per_mtok", {})
        return cls(id=d["id"], provider=d["provider"], model=d["model"], api_key_env=d["api_key_env"],
                   base_url=d.get("base_url", ""), price_in=price.get("input", 0.0),
                   price_out=price.get("output", 0.0), params=d.get("params", {}))

    @classmethod
    def http_target(cls, d: dict, targets: dict) -> "ModelSpec":
        """A system under test is named by target id only; its URL comes from the whitelist."""
        if any(k in d for k in ("base_url", "url", "model")):
            raise ValueError(f"{d['id']}: http_target takes `target: <id>` from the targets whitelist, not a URL")
        if d.get("target") not in targets:
            raise ValueError(f"{d['id']}: target {d.get('target')!r} is not in the targets whitelist "
                             f"{sorted(targets)}")
        t = targets[d["target"]]
        return cls(id=d["id"], provider="http_target", model=d["target"], api_key_env="",
                   base_url=t["base_url"], target=t)


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float


class MissingCredential(RuntimeError):
    pass


class ProviderError(RuntimeError):
    pass


class Provider:
    def __init__(self, spec: ModelSpec, client: httpx.AsyncClient, retries: int = 3):
        self.spec, self.client, self.retries = spec, client, retries
        self.key = os.environ.get(spec.api_key_env, "")
        if not self.key:
            raise MissingCredential(f"{spec.id}: environment variable {spec.api_key_env} is not set")

    def request(self, messages: list[dict], json_mode: bool) -> tuple[str, dict, dict]:
        raise NotImplementedError

    def parse(self, data: dict) -> tuple[str, int, int, float | None]:
        raise NotImplementedError

    async def complete(self, messages: list[dict], json_mode: bool = False) -> Completion:
        url, headers, body = self.request(messages, json_mode)
        for attempt in range(self.retries + 1):
            started = time.perf_counter()
            try:
                resp = await self.client.post(url, headers=headers, json=body)
            except httpx.TransportError as exc:
                if attempt == self.retries:
                    raise ProviderError(f"{self.spec.id}: transport error {type(exc).__name__}") from None
                await asyncio.sleep(2 ** attempt)
                continue
            latency = (time.perf_counter() - started) * 1000
            if resp.status_code in RETRY_STATUS and attempt < self.retries:
                await asyncio.sleep(2 ** attempt)
                continue
            if resp.status_code >= 400:
                raise ProviderError(f"{self.spec.id}: HTTP {resp.status_code} {resp.text[:200]}")
            text, tin, tout, reported_cost = self.parse(json.loads(resp.text, strict=False))
            cost = reported_cost if reported_cost is not None else (
                tin * self.spec.price_in + tout * self.spec.price_out) / 1e6
            return Completion(text, tin, tout, round(latency, 1), cost)
        raise ProviderError(f"{self.spec.id}: retries exhausted")


class OpenAICompatible(Provider):
    def request(self, messages, json_mode):
        body = {"model": self.spec.model, "messages": messages, **self.spec.params}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if "openrouter.ai" in self.spec.base_url:
            body["usage"] = {"include": True}   # OpenRouter returns the billed cost
        url = (self.spec.base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        return url, {"Authorization": f"Bearer {self.key}"}, body

    def parse(self, data):
        if not data.get("choices"):
            raise ProviderError(f"{self.spec.id}: empty response {str(data)[:200]}")
        usage = data.get("usage") or {}
        return (data["choices"][0]["message"].get("content") or "", usage.get("prompt_tokens", 0),
                usage.get("completion_tokens", 0), usage.get("cost"))


class Anthropic(Provider):
    def request(self, messages, json_mode):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        params = {"max_tokens": 1024, **self.spec.params}
        body = {"model": self.spec.model, "system": system,
                "messages": [m for m in messages if m["role"] != "system"], **params}
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        url = (self.spec.base_url or "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        return url, headers, body

    def parse(self, data):
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage") or {}
        return text, usage.get("input_tokens", 0), usage.get("output_tokens", 0), None


class Gemini(Provider):
    def request(self, messages, json_mode):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages if m["role"] != "system"]
        config = dict(self.spec.params)
        if "max_tokens" in config:
            config["maxOutputTokens"] = config.pop("max_tokens")
        if json_mode:
            config["responseMimeType"] = "application/json"
        body = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        base = (self.spec.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        return f"{base}/models/{self.spec.model}:generateContent", {"x-goog-api-key": self.key}, body

    def parse(self, data):
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError(f"{self.spec.id}: no candidates {str(data)[:200]}")
        text = "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))
        usage = data.get("usageMetadata") or {}
        return text, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0), None


def resolve(obj, path: str):
    """'a.b', 'rounds.-1.x' (list index) or 'items[].title' (map over a list); missing -> None."""
    values, mapped = [obj], False
    for part in path.split("."):
        many = part.endswith("[]")
        key = part[:-2] if many else part
        nxt = []
        for v in values:
            if isinstance(v, list) and key.lstrip("-").isdigit():
                v = v[int(key)] if -len(v) <= int(key) < len(v) else None
            else:
                v = v.get(key) if isinstance(v, dict) else None
            if many:
                nxt.extend(v if isinstance(v, list) else [])
            else:
                nxt.append(v)
        values, mapped = nxt, mapped or many
    return values if mapped else values[0]


class HttpTarget(Provider):
    """Black-box adapter for a deployed Q&A system, reached only through the `targets` whitelist.

    Flow: optional session GET (cookies stay in the client), POST the question, then either read the
    answer from that response or, when `id_path` is set, poll `poll_path` until `done_path` is truthy.
    Only the last user message is sent: never the system prompt, `expected` or `checks`. Every request
    is bounded by `max_response_bytes`; the whole question by `timeout_s`. Timeouts, oversize bodies,
    non-2xx and failed answers raise ProviderError, which the runner records as that case's error.
    There are no retries: each POST may spend the target's visitor quota.
    """

    DEFAULT_TIMEOUT_S = 30.0
    DEFAULT_MAX_BYTES = 64 * 1024

    def __init__(self, spec: ModelSpec, client: httpx.AsyncClient, retries: int = 0):
        self.spec, self.client, self.retries, self.key = spec, client, 0, ""
        t = spec.target
        if not spec.base_url.startswith("https://") or "/" in spec.base_url[len("https://"):].rstrip("/"):
            raise ValueError(f"{spec.id}: target base_url must be https://host, got {spec.base_url!r}")
        for name in ("session_path", "ask_path", "poll_path"):
            path = t.get(name)
            if path is not None and (not path.startswith("/") or path.startswith("//") or "://" in path):
                raise ValueError(f"{spec.id}: {name} must be a path on the target host, got {path!r}")
        if not t.get("ask_path") or not t.get("answer_path"):
            raise ValueError(f"{spec.id}: target needs ask_path and answer_path")
        self.base = spec.base_url.rstrip("/")
        self.timeout_s = float(t.get("timeout_s", self.DEFAULT_TIMEOUT_S))
        self.max_bytes = int(t.get("max_response_bytes", self.DEFAULT_MAX_BYTES))
        self._session_open = False

    async def _send(self, method: str, path: str, body: dict | None = None):
        try:
            # Origin = the target itself, as its own web page would send (same-origin CSRF checks).
            async with self.client.stream(method, self.base + path, json=body, follow_redirects=False,
                                          headers={"Accept": "application/json", "Origin": self.base}) as resp:
                raw = bytearray()
                async for chunk in resp.aiter_bytes():
                    raw += chunk
                    if len(raw) > self.max_bytes:
                        raise ProviderError(f"{self.spec.id}: response from {path} exceeds {self.max_bytes} bytes")
        except httpx.TransportError as exc:
            raise ProviderError(f"{self.spec.id}: transport error {type(exc).__name__} on {path}") from None
        text = raw.decode("utf-8", "replace")
        if not 200 <= resp.status_code < 300:
            raise ProviderError(f"{self.spec.id}: HTTP {resp.status_code} on {method} {path} {text[:200]}")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise ProviderError(f"{self.spec.id}: non-JSON response from {path}") from None

    async def _ask(self, question: str) -> dict:
        t = self.spec.target
        if t.get("session_path") and not self._session_open:
            self._session_open = True
            await self._send("GET", t["session_path"])
        data = await self._send("POST", t["ask_path"], {**t.get("ask_body", {}), t.get("question_field", "question"): question})
        if t.get("id_path"):
            ident = resolve(data, t["id_path"])
            if not isinstance(ident, (str, int)):
                raise ProviderError(f"{self.spec.id}: no id at {t['id_path']} in the ask response")
            poll = t["poll_path"].replace("{id}", str(ident))
            while True:
                await asyncio.sleep(float(t.get("poll_interval_s", 2)))
                data = await self._send("GET", poll)
                if resolve(data, t["done_path"]):
                    break
        status = resolve(data, t["status_path"]) if t.get("status_path") else None
        if t.get("ok_status") and status != t["ok_status"]:
            raise ProviderError(f"{self.spec.id}: answer finished with status {status!r}")
        return data

    async def complete(self, messages: list[dict], json_mode: bool = False) -> Completion:
        question = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        t, started = self.spec.target, time.perf_counter()
        try:
            data = await asyncio.wait_for(self._ask(question), self.timeout_s)
        except asyncio.TimeoutError:
            raise ProviderError(f"{self.spec.id}: no answer within {self.timeout_s:g}s") from None
        latency = (time.perf_counter() - started) * 1000
        answer = resolve(data, t["answer_path"])
        if not isinstance(answer, str):
            raise ProviderError(f"{self.spec.id}: no answer text at {t['answer_path']}")
        def strings(key):
            return [str(x) for x in (resolve(data, t[key]) or []) if x is not None] if t.get(key) else []
        out = {"answer": answer, "citations": strings("citations_path"), "quotes": strings("quotes_path")}
        tin = resolve(data, t["input_tokens_path"]) if t.get("input_tokens_path") else 0
        tout = resolve(data, t["output_tokens_path"]) if t.get("output_tokens_path") else 0
        # ponytail: cost is the target owner's bill, not visible to a black-box client; recorded as 0.
        return Completion(json.dumps(out, ensure_ascii=False), int(tin or 0), int(tout or 0), round(latency, 1), 0.0)


PROVIDERS = {"openai_compatible": OpenAICompatible, "anthropic": Anthropic, "gemini": Gemini,
             "http_target": HttpTarget}


def make_provider(spec: ModelSpec, client: httpx.AsyncClient) -> Provider:
    try:
        return PROVIDERS[spec.provider](spec, client)
    except KeyError:
        raise ValueError(f"{spec.id}: unknown provider {spec.provider!r}; use one of {sorted(PROVIDERS)}") from None
