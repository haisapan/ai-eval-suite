"""Single-file HTML benchmark report (opens offline; data embedded as JSON)."""

from __future__ import annotations

import json
from importlib.resources import files

from .compare import diff, summarize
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


def build_report(records: list[dict], meta: dict, pairs: list[tuple[str, str]],
                 datasets: list[Dataset] | None = None) -> str:
    summary = summarize(records)
    model_order = [m["id"] for m in meta.get("models", [])] or sorted({r["model"] for r in records})
    prompt_order = [p["id"] for p in meta.get("prompts", [])] or sorted({r["prompt_version"] for r in records})
    variants = [f"{m}@{p}" for m in model_order for p in prompt_order if f"{m}@{p}" in summary]
    slim = []
    for r in records:
        r = dict(r)
        if r["output"] and len(r["output"]) > MAX_OUTPUT_CHARS:
            r["output"] = r["output"][:MAX_OUTPUT_CHARS] + " …[truncated]"
        slim.append(r)
    payload = {
        "meta": meta, "summary": summary, "variants": variants, "models": model_order, "prompts": prompt_order,
        "diffs": [diff(records, b, c) for b, c in pairs],
        "records": slim, "cases": case_index(datasets or []),
    }
    # "</" cannot appear inside the <script> data block.
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    template = files("eval_suite").joinpath("report_template.html").read_text(encoding="utf-8")
    return template.replace("/*__DATA__*/null", data)
