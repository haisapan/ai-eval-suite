"""Variant summaries, baseline-vs-candidate diff, and the CI gate."""

from __future__ import annotations

from collections import defaultdict
from statistics import mean

from .judge import DIMENSIONS


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile; None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * p // 100))  # ceil(n * p / 100)
    return ordered[int(rank) - 1]


def _rate(rows: list[dict], key: str = "passed") -> float:
    return round(sum(bool(r[key]) for r in rows) / len(rows), 4) if rows else 0.0


def summarize(records: list[dict]) -> dict[str, dict]:
    by_variant = defaultdict(list)
    for r in records:
        by_variant[r["variant"]].append(r)
    out = {}
    for variant, rows in by_variant.items():
        lat = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]
        judged = [r["judge"] for r in rows if r.get("judge") and r["judge"].get("scores")]
        by_ds = defaultdict(list)
        for r in rows:
            by_ds[r["dataset"]].append(r)
        out[variant] = {
            "model": rows[0]["model"], "prompt_version": rows[0]["prompt_version"], "cases": len(rows),
            "pass_rate": _rate(rows), "det_pass_rate": _rate(rows, "det_pass"),
            "judge_pass_rate": _rate([{"p": j["passed"]} for j in judged], "p"),
            "judge_means": {d: round(mean(j["scores"][d] for j in judged
                                          if isinstance(j["scores"].get(d), (int, float))), 2)
                            if judged else None for d in DIMENSIONS},
            "by_dataset": {ds: _rate(v) for ds, v in sorted(by_ds.items())},
            "p50_ms": percentile(lat, 50), "p95_ms": percentile(lat, 95),
            "input_tokens": sum(r["input_tokens"] for r in rows),
            "output_tokens": sum(r["output_tokens"] for r in rows),
            "cost_usd": round(sum(r["cost_usd"] for r in rows), 6),
            "judge_cost_usd": round(sum((r.get("judge") or {}).get("cost_usd", 0.0) for r in rows), 6),
            "errors": sum(1 for r in rows if r["error"]),
            "critical_failures": sum(1 for r in rows if any(c["critical"] and not c["passed"] for c in r["checks"])
                                     or r["error"]),
        }
    return out


def diff(records: list[dict], baseline: str, candidate: str) -> dict:
    base = {(r["dataset"], r["case_id"]): r for r in records if r["variant"] == baseline}
    cand = {(r["dataset"], r["case_id"]): r for r in records if r["variant"] == candidate}
    if not base or not cand:
        raise ValueError(f"no records for {baseline if not base else candidate}")
    rows = []
    for key in sorted(base.keys() & cand.keys()):
        b, c = base[key], cand[key]
        status = ("fixed" if c["passed"] and not b["passed"] else
                  "regressed" if b["passed"] and not c["passed"] else
                  "unchanged_pass" if c["passed"] else "unchanged_fail")
        newly_critical = [x["name"] for x in c["checks"] if x["critical"] and not x["passed"]
                          and not any(y["name"] == x["name"] and not y["passed"] for y in b["checks"])]
        rows.append({"dataset": key[0], "case_id": key[1], "status": status,
                     "critical": status == "regressed" and bool(newly_critical or c["error"]),
                     "newly_failed_critical_checks": newly_critical})
    s = summarize([r for r in records if r["variant"] in (baseline, candidate)])
    sb, sc = s[baseline], s[candidate]

    def delta(k):
        return None if sb[k] is None or sc[k] is None else round(sc[k] - sb[k], 4)

    counts = defaultdict(int)
    for row in rows:
        counts[row["status"]] += 1
    return {"baseline": baseline, "candidate": candidate, "cases": rows, "counts": dict(counts),
            "baseline_summary": sb, "candidate_summary": sc,
            "delta": {k: delta(k) for k in ("pass_rate", "det_pass_rate", "judge_pass_rate",
                                            "p50_ms", "p95_ms", "cost_usd")},
            "by_dataset_delta": {ds: round(sc["by_dataset"].get(ds, 0) - v, 4)
                                 for ds, v in sb["by_dataset"].items()},
            "critical_regressions": [r for r in rows if r["critical"]]}


def gate(d: dict, min_pass_rate: float | None = None, max_regressions: int | None = None,
         fail_on_critical: bool = True) -> list[str]:
    """Return the reasons the candidate must not ship; empty means the gate passes."""
    reasons = []
    rate = d["candidate_summary"]["pass_rate"]
    if min_pass_rate is not None and rate < min_pass_rate:
        reasons.append(f"pass rate {rate:.1%} is below the {min_pass_rate:.1%} threshold")
    regressed = d["counts"].get("regressed", 0)
    if max_regressions is not None and regressed > max_regressions:
        reasons.append(f"{regressed} regressions exceed the limit of {max_regressions}")
    if fail_on_critical and d["critical_regressions"]:
        ids = ", ".join(r["case_id"] for r in d["critical_regressions"])
        reasons.append(f"critical regressions: {ids}")
    return reasons


def _pct(x):
    return "n/a" if x is None else f"{x * 100:+.1f} pp"


def diff_markdown(d: dict, reasons: list[str] | None = None) -> str:
    b, c = d["baseline_summary"], d["candidate_summary"]
    lines = [f"## {d['baseline']} → {d['candidate']}", "",
             "| metric | baseline | candidate | delta |", "|---|---|---|---|",
             f"| pass rate | {b['pass_rate']:.1%} | {c['pass_rate']:.1%} | {_pct(d['delta']['pass_rate'])} |",
             f"| deterministic pass | {b['det_pass_rate']:.1%} | {c['det_pass_rate']:.1%} | {_pct(d['delta']['det_pass_rate'])} |",
             f"| judge pass | {b['judge_pass_rate']:.1%} | {c['judge_pass_rate']:.1%} | {_pct(d['delta']['judge_pass_rate'])} |",
             f"| p50 latency (ms) | {b['p50_ms']} | {c['p50_ms']} | {d['delta']['p50_ms']} |",
             f"| p95 latency (ms) | {b['p95_ms']} | {c['p95_ms']} | {d['delta']['p95_ms']} |",
             f"| cost (USD) | {b['cost_usd']:.5f} | {c['cost_usd']:.5f} | {d['delta']['cost_usd']:+.5f} |", "",
             "Cases: " + ", ".join(f"{k} {v}" for k, v in sorted(d["counts"].items())), ""]
    for status in ("fixed", "regressed"):
        ids = [f"{r['dataset']}/{r['case_id']}" + (" (CRITICAL)" if r["critical"] else "")
               for r in d["cases"] if r["status"] == status]
        lines.append(f"- **{status}** ({len(ids)}): " + (", ".join(ids) or "none"))
    if reasons is not None:
        lines += ["", "**Gate: FAIL**" if reasons else "**Gate: PASS**"] + [f"- {x}" for x in reasons]
    return "\n".join(lines) + "\n"


def stability(runs: dict[str, list[dict]]) -> dict:
    """Multi-run stability: the same variants and cases run several times (different --run-tag).

    Per variant: pass rate in each run, mean, min, max and spread, and how many cases passed in
    every run, failed in every run, or flipped between runs (flaky). Only cases present in every
    run are compared.
    """
    labels = list(runs)
    per_run = {label: {(r["variant"], r["dataset"], r["case_id"]): r["passed"] for r in recs}
               for label, recs in runs.items()}
    shared = set.intersection(*(set(m) for m in per_run.values())) if per_run else set()
    variants = sorted({k[0] for k in shared})
    out = {"runs": labels, "variants": {}}
    for v in variants:
        keys = sorted(k for k in shared if k[0] == v)
        rates = [round(sum(per_run[lb][k] for k in keys) / len(keys), 4) for lb in labels]
        flaky = [{"dataset": k[1], "case_id": k[2], "results": [per_run[lb][k] for lb in labels]}
                 for k in keys if len({per_run[lb][k] for lb in labels}) > 1]
        always = sum(all(per_run[lb][k] for lb in labels) for k in keys)
        out["variants"][v] = {
            "cases": len(keys), "pass_rates": dict(zip(labels, rates)),
            "mean": round(mean(rates), 4), "min": min(rates), "max": max(rates),
            "spread": round(max(rates) - min(rates), 4),
            "always_pass": always, "always_fail": len(keys) - always - len(flaky), "flaky": flaky,
        }
    return out


def stability_markdown(s: dict) -> str:
    lines = [f"## Multi-run stability ({len(s['runs'])} runs: {', '.join(s['runs'])})", "",
             "| variant | " + " | ".join(s["runs"]) + " | mean | min–max | spread | always pass | always fail | flaky |",
             "|---|" + "---|" * (len(s["runs"]) + 6)]
    for v, x in s["variants"].items():
        rates = " | ".join(f"{x['pass_rates'][lb]:.1%}" for lb in s["runs"])
        lines.append(f"| {v} | {rates} | {x['mean']:.1%} | {x['min']:.1%}–{x['max']:.1%} | "
                     f"{x['spread'] * 100:.1f} pp | {x['always_pass']} | {x['always_fail']} | {len(x['flaky'])} |")
    lines.append("")
    for v, x in s["variants"].items():
        if x["flaky"]:
            cases = ", ".join(f"{f['dataset']}/{f['case_id']} ({''.join('P' if p else 'F' for p in f['results'])})"
                              for f in x["flaky"])
            lines.append(f"- **{v}** flaky ({len(x['flaky'])}): {cases}")
    return "\n".join(lines) + "\n"
