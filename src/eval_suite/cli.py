"""Command line: run, compare (with CI gate), report."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import yaml

from .compare import diff, diff_markdown, gate, summarize
from .dataset import load_dataset
from .judge import export_review
from .providers import MissingCredential, ModelSpec
from .runner import load_prompt, read_results, run_eval, write_results


def load_config(path: Path) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg["_root"] = path.parent
    return cfg


def _pick(items, wanted: str | None, key):
    if not wanted:
        return items
    names = wanted.split(",")
    chosen = [i for i in items if key(i) in names]
    unknown = set(names) - {key(i) for i in chosen}
    if unknown:
        raise SystemExit(f"unknown selection: {sorted(unknown)}")
    return chosen


def print_summary(summary: dict) -> None:
    print(f"{'variant':38} {'pass':>6} {'rules':>6} {'judge':>6} {'p50ms':>7} {'p95ms':>7} {'cost$':>8}")
    for v, s in sorted(summary.items()):
        print(f"{v:38} {s['pass_rate']:6.1%} {s['det_pass_rate']:6.1%} {s['judge_pass_rate']:6.1%} "
              f"{s['p50_ms'] or 0:7.0f} {s['p95_ms'] or 0:7.0f} {s['cost_usd']:8.4f}")


def cmd_run(args) -> int:
    cfg = load_config(Path(args.config))
    root = cfg["_root"]
    datasets = _pick([load_dataset(root / p) for p in cfg["datasets"]], args.datasets, lambda d: d.name)
    prompts = _pick([load_prompt(root / p) for p in cfg["prompts"]], args.prompts, lambda p: p.id)
    models = _pick([ModelSpec.from_dict(m) for m in cfg["models"]], args.models, lambda m: m.id)
    judge = None if args.no_judge or not cfg.get("judge") else ModelSpec.from_dict(cfg["judge"])
    cache = None if args.no_cache else root / cfg.get("cache_dir", ".cache")
    try:
        records, meta = asyncio.run(run_eval(datasets, prompts, models, judge, cache,
                                             cfg.get("concurrency", 8), limit=args.limit))
    except MissingCredential as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    write_results(records, meta, out)
    if judge:
        n = export_review(records, out / "human_review_sample.csv", cfg.get("review_sample_size", 24))
        print(f"human review sample: {n} rows -> {out / 'human_review_sample.csv'}")
    print_summary(summarize(records))
    errors = sum(1 for r in records if r["error"])
    print(f"{len(records)} records, {errors} errors, {meta['wall_seconds']}s -> {out}")
    return 1 if errors == len(records) else 0


def cmd_compare(args) -> int:
    records, _ = read_results(Path(args.results))
    d = diff(records, args.baseline, args.candidate)
    reasons = gate(d, args.min_pass_rate, args.max_regressions, not args.allow_critical)
    md = diff_markdown(d, reasons)
    print(md)
    if args.markdown:
        Path(args.markdown).write_text(md, encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps({**d, "gate_failures": reasons}, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    return 1 if reasons else 0


def cmd_report(args) -> int:
    from .report import build_report  # keeps run/compare free of the HTML template

    records, meta = read_results(Path(args.results))
    cfg = load_config(Path(args.config)) if args.config and Path(args.config).exists() else None
    pairs = [p.split(":", 1) for p in args.pair] if args.pair else []
    if not pairs and cfg:
        pairs = [(c["baseline"], c["candidate"]) for c in cfg.get("comparisons", [])]
    datasets = [load_dataset(cfg["_root"] / p) for p in cfg["datasets"]] if cfg else []
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(build_report(records, meta, pairs, datasets), encoding="utf-8")
    print(f"report -> {args.out}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="eval-suite", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run models x prompt versions over the golden sets")
    r.add_argument("--config", default="eval.yaml")
    r.add_argument("--out", default="results/latest")
    r.add_argument("--models", help="comma-separated model ids from the config")
    r.add_argument("--prompts", help="comma-separated prompt version ids")
    r.add_argument("--datasets", help="comma-separated dataset names")
    r.add_argument("--limit", type=int, help="first N cases per dataset (smoke runs)")
    r.add_argument("--no-judge", action="store_true")
    r.add_argument("--no-cache", action="store_true")
    r.set_defaults(fn=cmd_run)

    c = sub.add_parser("compare", help="diff two variants and apply the regression gate")
    c.add_argument("--results", default="results/latest")
    c.add_argument("--baseline", required=True, help="variant, e.g. gpt-4o-mini@v1_baseline")
    c.add_argument("--candidate", required=True)
    c.add_argument("--min-pass-rate", type=float)
    c.add_argument("--max-regressions", type=int)
    c.add_argument("--allow-critical", action="store_true", help="do not fail on critical regressions")
    c.add_argument("--markdown", help="write the diff summary here")
    c.add_argument("--json", help="write the full diff here")
    c.set_defaults(fn=cmd_compare)

    h = sub.add_parser("report", help="build the single-file HTML benchmark report")
    h.add_argument("--results", default="results/latest")
    h.add_argument("--config", default="eval.yaml", help="reads `comparisons` when --pair is not given")
    h.add_argument("--pair", action="append", help="baseline:candidate (repeatable)")
    h.add_argument("--out", default="reports/benchmark-report.html")
    h.set_defaults(fn=cmd_report)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
