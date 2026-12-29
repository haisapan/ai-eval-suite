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
from .judge import RUBRIC_VERSION, judge_messages, parse_judgement
from .providers import Completion, ModelSpec, Provider, ProviderError, make_provider

_VAR = re.compile(r"\{\{(\w+)\}\}")
JUDGE_ATTEMPTS = 2  # one retry for an invalid judge reply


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

    def key(self, spec: ModelSpec, messages: list[dict], json_mode: bool, attempt: int = 0) -> str:
        parts = [spec.provider, spec.base_url, spec.model, spec.params, messages, json_mode]
        if self.run_tag:  # empty tag keeps the pre-salt keys, so old caches stay valid
            parts.append({"run_tag": self.run_tag})
        if attempt:  # a retry after an invalid reply must not replay that reply from the cache
            parts.append({"attempt": attempt})
        blob = json.dumps(parts, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> Completion | None:
        path = self.root and self.root / f"{key}.json"
        return Completion(**json.loads(path.read_text())) if path and path.exists() else None

    def put(self, key: str, completion: Completion) -> None:
        if self.root:
            (self.root / f"{key}.json").write_text(json.dumps(asdict(completion), ensure_ascii=False))


async def _call(provider: Provider, messages, json_mode, cache: Cache, sem: asyncio.Semaphore, attempt: int = 0):
    key = cache.key(provider.spec, messages, json_mode, attempt)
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
    _regrade(record, case, ds)
    if judge:
        record["judge"] = await _judge(judge, ds, case, c.text, cache, sem)
    _finalize(record)
    return record


def _regrade(record: dict, case: Case, ds: Dataset) -> None:
    _, results = grade(case, ds.output_schema, record["output"])
    record["checks"] = as_dicts(results)
    record["det_pass"] = all(r.passed for r in results)


async def _judge(judge: Provider, ds: Dataset, case: Case, text: str, cache: Cache,
                 sem: asyncio.Semaphore) -> dict:
    """Judge one answer against the dataset-level contract (task + schema + reviewer notes).

    An invalid reply (no JSON, scores outside 1-5) is retried once; if it is still invalid the
    record carries judge_error=True. cost_usd sums the billed cost of every attempt; `cached` is
    True when every attempt was replayed from the cache (nothing billed this time).
    """
    messages = judge_messages(ds.task, case, text, ds.output_schema)
    cost, tokens_in, tokens_out, hits = 0.0, 0, 0, []
    try:
        for attempt in range(JUDGE_ATTEMPTS):
            jc, hit = await _call(judge, messages, False, cache, sem, attempt)
            verdict = parse_judgement(jc.text)
            cost, tokens_in, tokens_out = cost + jc.cost_usd, tokens_in + jc.input_tokens, tokens_out + jc.output_tokens
            hits.append(hit)
            if not verdict["judge_error"]:
                break
        return {**verdict, "cost_usd": round(cost, 8), "cached": all(hits), "attempts": len(hits),
                "rubric_version": RUBRIC_VERSION, "input_tokens": tokens_in, "output_tokens": tokens_out}
    except ProviderError as exc:
        return {"scores": {}, "passed": False, "deductions": [], "verdict_raw": None, "judge_error": True,
                "verdict_agrees": None, "error": str(exc), "cost_usd": 0.0, "rubric_version": RUBRIC_VERSION}


def _finalize(record: dict) -> None:
    j = record["judge"]
    record["rubric_version"] = j.get("rubric_version", "rubric-v1") if j else None
    record["passed"] = record["det_pass"] and (j is None or j["passed"])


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


class RejudgeError(ValueError):
    pass


async def rejudge_records(records: list[dict], datasets: list[Dataset], judge_spec: ModelSpec | None,
                          cache_dir: Path | None, mode: str = "all", concurrency: int = 8,
                          client: httpx.AsyncClient | None = None) -> tuple[list[dict], float]:
    """Re-grade frozen answers with the current rules and/or rubric. There is no generation path:
    only the judge provider is ever built, and the answer text, generation latency, tokens and cost
    are copied from the source record. mode: "all" | "rules" (rules only) | "judge" (judge only).

    Returns (new records, wall seconds). Each new record keeps a `previous` snapshot for flip reports.
    """
    if mode not in ("all", "rules", "judge"):
        raise ValueError(f"mode must be all, rules or judge, got {mode!r}")
    if mode != "rules" and judge_spec is None:
        raise RejudgeError("re-judging needs a judge in the config")
    cases = {(d.name, c.id): (d, c) for d in datasets for c in d.cases}
    missing = sorted({f"{r['dataset']}/{r['case_id']}" for r in records} - {f"{k[0]}/{k[1]}" for k in cases})
    if missing:
        raise RejudgeError(f"cases not in the current datasets: {missing[:5]}")
    frozen = [r for r in records if r.get("output") is None and not r.get("error")]
    if frozen:
        raise RejudgeError(f"{len(frozen)} records have neither an answer nor an error; refusing to guess")
    own_client = client is None and mode != "rules"
    client = client or (httpx.AsyncClient(timeout=httpx.Timeout(90.0)) if mode != "rules" else None)
    started = time.time()
    try:
        judge = make_provider(judge_spec, client) if mode != "rules" else None
        sem = asyncio.Semaphore(concurrency)
        caches: dict[str, Cache] = {}

        async def one(src: dict) -> dict:
            r = json.loads(json.dumps(src))  # deep copy; the source list is never mutated
            r["previous"] = {"det_pass": src["det_pass"], "judge_passed": (src.get("judge") or {}).get("passed"),
                             "passed": src["passed"], "rubric_version": src.get("rubric_version", "rubric-v1"),
                             "failed_checks": [c["name"] for c in src["checks"] if not c["passed"]]}
            if r.get("error"):  # generation failed: nothing to grade, stays a failure
                return r
            ds, case = cases[(r["dataset"], r["case_id"])]
            if mode != "judge":
                _regrade(r, case, ds)
            if mode != "rules":
                # salt with the source run's tag so each run keeps its own judge sample (stability)
                tag = r.get("run_tag", "")
                cache = caches.setdefault(tag, Cache(cache_dir, tag))
                r["judge"] = await _judge(judge, ds, case, r["output"], cache, sem)
            _finalize(r)
            r["engine_version"] = engine_version()
            return r

        out = await asyncio.gather(*(one(r) for r in records))
    finally:
        if own_client:
            await client.aclose()
    return list(out), round(time.time() - started, 1)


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
