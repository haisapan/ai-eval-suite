"""Async runner: every (model, prompt_version) x case, then deterministic grading and the judge.

The on-disk cache doubles as the checkpoint: each finished call is stored under
the hash of its exact request, so an interrupted run resumes where it stopped and
a changed prompt or model invalidates only the calls it affects. A non-empty
`run_tag` salts that hash, so `--run-tag run-2` makes fresh calls for a repeat run
(multi-run stability) while still resuming within that run.
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import re
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
import yaml

from .dataset import Case, Dataset
from .graders import as_dicts, grade
from .judge import judge_messages, parse_judgement
from .providers import Completion, ModelSpec, Provider, ProviderError, make_provider

_VAR = re.compile(r"\{\{(\w+)\}\}")


@dataclass
class PromptVersion:
    id: str
    description: str
    json_mode: bool
    tasks: dict  # dataset name -> {"system": str, "user": str}


def load_prompt(path: str | Path) -> PromptVersion:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return PromptVersion(raw["id"], raw.get("description", "").strip(), bool(raw.get("json_mode")), raw["tasks"])


def render(template: str, variables: dict) -> str:
    def sub(match):
        if match.group(1) not in variables:
            raise KeyError(f"template variable {{{{{match.group(1)}}}}} has no value")
        return variables[match.group(1)]
    return _VAR.sub(sub, template)


def build_messages(prompt: PromptVersion, dataset: str, case: Case) -> list[dict]:
    task = prompt.tasks[dataset]
    return [{"role": "system", "content": render(task["system"], case.input).strip()},
            {"role": "user", "content": render(task["user"], case.input).strip()}]


@functools.cache
def engine_version() -> str:
    """Short git sha of the engine checkout, or "unknown" outside a git work tree."""
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent,
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out.stdout.strip() or "unknown"


class Cache:
    def __init__(self, root: Path | None, run_tag: str = ""):
        self.root, self.run_tag = root, run_tag
        if root:
            root.mkdir(parents=True, exist_ok=True)

    def key(self, spec: ModelSpec, messages: list[dict], json_mode: bool) -> str:
        parts = [spec.provider, spec.base_url, spec.model, spec.params, messages, json_mode]
        if self.run_tag:  # empty tag keeps the pre-salt keys, so old caches stay valid
            parts.append({"run_tag": self.run_tag})
        blob = json.dumps(parts, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> Completion | None:
        path = self.root and self.root / f"{key}.json"
        return Completion(**json.loads(path.read_text())) if path and path.exists() else None

    def put(self, key: str, completion: Completion) -> None:
        if self.root:
            (self.root / f"{key}.json").write_text(json.dumps(asdict(completion), ensure_ascii=False))


async def _call(provider: Provider, messages, json_mode, cache: Cache, sem: asyncio.Semaphore):
    key = cache.key(provider.spec, messages, json_mode)
    hit = cache.get(key)
    if hit:
        return hit, True
    async with sem:
        completion = await provider.complete(messages, json_mode)
    cache.put(key, completion)
    return completion, False


async def _evaluate(case: Case, ds: Dataset, prompt: PromptVersion, provider: Provider,
                    judge: Provider | None, cache: Cache, sem: asyncio.Semaphore) -> dict:
    record = {"variant": f"{provider.spec.id}@{prompt.id}", "model": provider.spec.id,
              "prompt_version": prompt.id, "dataset": ds.name, "case_id": case.id,
              "category": case.category, "language": case.language, "tags": case.tags,
              "output": None, "error": None, "latency_ms": None, "input_tokens": 0,
              "output_tokens": 0, "cost_usd": 0.0, "cached": False, "checks": [],
              "run_tag": cache.run_tag, "engine_version": engine_version(),
              "det_pass": False, "judge": None, "passed": False}
    messages = build_messages(prompt, ds.name, case)
    try:
        c, cached = await _call(provider, messages, prompt.json_mode, cache, sem)
    except ProviderError as exc:
        record["error"] = str(exc)
        return record
    record.update(output=c.text, latency_ms=c.latency_ms, input_tokens=c.input_tokens,
                  output_tokens=c.output_tokens, cost_usd=c.cost_usd, cached=cached)
    _, results = grade(case, ds.output_schema, c.text)
    record["checks"] = as_dicts(results)
    record["det_pass"] = all(r.passed for r in results)
    if judge:
        try:
            jc, _ = await _call(judge, judge_messages(ds.task, case, c.text), False, cache, sem)
            record["judge"] = {**parse_judgement(jc.text), "cost_usd": jc.cost_usd,
                               "input_tokens": jc.input_tokens, "output_tokens": jc.output_tokens}
        except ProviderError as exc:
            record["judge"] = {"scores": {}, "passed": False, "deductions": [], "verdict_raw": None,
                               "error": str(exc), "cost_usd": 0.0}
    record["passed"] = record["det_pass"] and (record["judge"] is None or record["judge"]["passed"])
    return record


async def run_eval(datasets: list[Dataset], prompts: list[PromptVersion], models: list[ModelSpec],
                   judge_spec: ModelSpec | None, cache_dir: Path | None, concurrency: int = 8,
                   client: httpx.AsyncClient | None = None, limit: int | None = None,
                   run_tag: str = "") -> tuple[list[dict], dict]:
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(90.0))
    started = time.time()
    try:
        providers = [make_provider(m, client) for m in models]
        judge = make_provider(judge_spec, client) if judge_spec else None
        cache, sem = Cache(cache_dir, run_tag), asyncio.Semaphore(concurrency)
        jobs = [_evaluate(case, ds, prompt, prov, judge, cache, sem)
                for prov in providers for prompt in prompts for ds in datasets
                for case in ds.cases[:limit]]
        records = await asyncio.gather(*jobs)
    finally:
        if own_client:
            await client.aclose()
    meta = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
            "wall_seconds": round(time.time() - started, 1),
            "run_tag": run_tag, "engine_version": engine_version(),
            "models": [{"id": m.id, "provider": m.provider, "model": m.model,
                        "price_per_mtok": {"input": m.price_in, "output": m.price_out}} for m in models],
            "judge": {"id": judge_spec.id, "model": judge_spec.model} if judge_spec else None,
            "prompts": [{"id": p.id, "description": p.description, "json_mode": p.json_mode} for p in prompts],
            "datasets": [{"name": d.name, "cases": len(d.cases[:limit])} for d in datasets]}
    return records, meta


def write_results(records: list[dict], meta: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "results.jsonl").open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out_dir / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def read_results(out_dir: Path) -> tuple[list[dict], dict]:
    lines = (out_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
    meta_path = out_dir / "run_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    return [json.loads(line) for line in lines if line.strip()], meta
