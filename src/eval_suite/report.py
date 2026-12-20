"""Single-file HTML benchmark report (opens offline; data embedded as JSON)."""

from __future__ import annotations

import json
from importlib.resources import files

from .compare import diff, percentile, summarize
from .dataset import Dataset

MAX_OUTPUT_CHARS = 4000


def case_index(datasets: list[Dataset]) -> dict:
    """Case-specific inputs for the explorer; blocks shared by every case (catalog, policy) are dropped."""
    out = {}
    for ds in datasets:
        shared = {k for k in ds.cases[0].input if all(c.input.get(k) == ds.cases[0].input[k] for c in ds.cases)}
        for c in ds.cases:
            out[f"{ds.name}/{c.id}"] = {
                "input": {k: v for k, v in c.input.items() if k not in shared and k != "documents"},
                "retrieved": c.context_ids, "reference": c.reference, "expected": c.expected,
                "category": c.category, "language": c.language, "tags": c.tags,
            }
    return out


def _slim(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        r = dict(r)
        if r["output"] and len(r["output"]) > MAX_OUTPUT_CHARS:
            r["output"] = r["output"][:MAX_OUTPUT_CHARS] + " …[truncated]"
        out.append(r)
    return out


def _grounded(r: dict) -> tuple[int, int]:
    """(quotes found, quotes returned) from the grounded check's detail, e.g. '5/5 quotes found ...'."""
    for c in r["checks"]:
        if c["name"].startswith("grounded") and "/" in c["detail"]:
            found, total = c["detail"].split(" ", 1)[0].split("/")
            return int(found), int(total)
    return 0, 0


def live_section(records: list[dict], meta: dict, datasets: list[Dataset], targets: dict,
                 history: list[tuple[str, list[dict]]] | None = None) -> dict:
    """End-to-end numbers for a live HttpTarget run: pass, citation hit, quote grounding, refusals,
    latency, and (optionally) how the judge's verdicts moved across earlier judge passes."""
    def citation_ok(r):
        return any(c["name"].startswith("citations") and c["passed"] for c in r["checks"])

    answerable = [r for r in records if r["category"] != "refusal_trap"]
    traps = [r for r in records if r["category"] == "refusal_trap"]
    lat = [r["latency_ms"] for r in records if r["latency_ms"] is not None]
    n = len(records)
    return {
        # not slimmed: a live answer is JSON (answer, citations, quotes) and must stay parseable
        "meta": meta, "records": records, "cases": case_index(datasets),
        "targets": {k: {"base_url": v["base_url"]} for k, v in targets.items()},
        "kpis": {
            "cases": n, "errors": sum(1 for r in records if r["error"]),
            "pass_rate": round(sum(r["passed"] for r in records) / n, 4) if n else None,
            "det_pass_rate": round(sum(r["det_pass"] for r in records) / n, 4) if n else None,
            "judge_pass_rate": round(sum(bool((r.get("judge") or {}).get("passed")) for r in records) / n, 4) if n else None,
            "citation_hit": [sum(citation_ok(r) for r in answerable), len(answerable)],
            "quotes_grounded": [sum(_grounded(r)[0] for r in records), sum(_grounded(r)[1] for r in records)],
            "refusals_passed": [sum(r["passed"] for r in traps), len(traps)],
            "p50_ms": percentile(lat, 50), "p95_ms": percentile(lat, 95),
            "judge_cost_usd": round(sum((r.get("judge") or {}).get("cost_usd", 0.0) for r in records), 6),
        },
        "judge_history": [
            {"label": label, "n": len(rs), "det": sum(r["det_pass"] for r in rs),
             "judge": sum(bool((r.get("judge") or {}).get("passed")) for r in rs),
             "judge_errors": sum(bool((r.get("judge") or {}).get("error")) for r in rs)}
            for label, rs in (history or []) + ([("final", records)] if history else [])],
    }


def build_report(records: list[dict], meta: dict, pairs: list[tuple[str, str]],
                 datasets: list[Dataset] | None = None, stability: dict | None = None,
                 live: dict | None = None, calibration: dict | None = None) -> str:
    summary = summarize(records)
    model_order = [m["id"] for m in meta.get("models", [])] or sorted({r["model"] for r in records})
    prompt_order = [p["id"] for p in meta.get("prompts", [])] or sorted({r["prompt_version"] for r in records})
    variants = [f"{m}@{p}" for m in model_order for p in prompt_order if f"{m}@{p}" in summary]
    payload = {
        "meta": meta, "summary": summary, "variants": variants, "models": model_order, "prompts": prompt_order,
        "diffs": [diff(records, b, c) for b, c in pairs],
        "records": _slim(records), "cases": case_index(datasets or []),
        "stability": stability, "live": live, "calibration": calibration,
    }
    # "</" cannot appear inside the <script> data block.
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    template = files("eval_suite").joinpath("report_template.html").read_text(encoding="utf-8")
    return template.replace("/*__DATA__*/null", data)
