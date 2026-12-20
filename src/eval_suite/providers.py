"""LLM providers behind one async `complete()` call.

Supported wire formats: OpenAI-compatible chat completions (OpenAI, OpenRouter,
DeepSeek, DashScope, vLLM ...), Anthropic Messages, and Gemini generateContent.
Keys come only from the environment variable named by `api_key_env`; they are
never logged, cached or written to results.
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

    @classmethod
    def from_dict(cls, d: dict) -> "ModelSpec":
        price = d.get("price_per_mtok", {})
        return cls(id=d["id"], provider=d["provider"], model=d["model"], api_key_env=d["api_key_env"],
                   base_url=d.get("base_url", ""), price_in=price.get("input", 0.0),
                   price_out=price.get("output", 0.0), params=d.get("params", {}))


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


PROVIDERS = {"openai_compatible": OpenAICompatible, "anthropic": Anthropic, "gemini": Gemini}


def make_provider(spec: ModelSpec, client: httpx.AsyncClient) -> Provider:
    try:
        return PROVIDERS[spec.provider](spec, client)
    except KeyError:
        raise ValueError(f"{spec.id}: unknown provider {spec.provider!r}; use one of {sorted(PROVIDERS)}") from None
