"""Command line: run, rejudge (frozen answers), compare (with CI gate), stability, calibrate, report."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import yaml

from .compare import diff, diff_markdown, flips, flips_markdown, gate, stability, stability_markdown, summarize
from .dataset import load_dataset
from .judge import RUBRIC_VERSION, calibrate, calibration_markdown, export_review
from .providers import MissingCredential, ModelSpec
from .runner import RejudgeError, load_prompt, read_results, rejudge_records, run_eval, write_results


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
    models = _pick([ModelSpec.from_dict(m, cfg.get("targets")) for m in cfg["models"]], args.models, lambda m: m.id)
    judge = None if args.no_judge or not cfg.get("judge") else ModelSpec.from_dict(cfg["judge"])
    cache = None if args.no_cache else root / cfg.get("cache_dir", ".cache")
    try:
        records, meta = asyncio.run(run_eval(datasets, prompts, models, judge, cache,
                                             cfg.get("concurrency", 8), limit=args.limit,
                                             run_tag=args.run_tag))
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


def cmd_rejudge(args) -> int:
    """Re-grade frozen answers with the current rules and rubric. Never calls a model under test."""
    import time

    src = Path(args.source)
    src_dir = src if src.is_dir() else src.parent
    lines = (src / "results.jsonl" if src.is_dir() else src).read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    meta_path = src_dir / "run_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    cfg = load_config(Path(args.config))
    root = cfg["_root"]
    datasets = [load_dataset(root / p) for p in cfg["datasets"]]
    mode = "rules" if args.rules_only else "judge" if args.judge_only else "all"
    judge = ModelSpec.from_dict(cfg["judge"]) if cfg.get("judge") and mode != "rules" else None
    cache = root / cfg.get("cache_dir", ".cache")
    try:
        new, wall = asyncio.run(rejudge_records(records, datasets, judge, cache, mode, cfg.get("concurrency", 8)))
    except (MissingCredential, RejudgeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    judged = [r["judge"] for r in new if r.get("judge") and r.get("rubric_version") == RUBRIC_VERSION
              and mode != "rules"]
    fresh = [j for j in judged if not j.get("cached")]
    meta = {**meta, "rejudge": {
        "source": str(src), "mode": mode, "rejudged_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "wall_seconds": wall, "rubric_version": RUBRIC_VERSION if mode != "rules" else
        sorted({r.get("rubric_version") or "none" for r in new}),
        "judge": {"id": judge.id, "model": judge.model} if judge else None,
        "judge_calls": len(judged), "judge_cost_usd": round(sum(j.get("cost_usd", 0.0) for j in judged), 6),
        "judge_calls_billed_now": len(fresh),
        "judge_cost_usd_billed_now": round(sum(j.get("cost_usd", 0.0) for j in fresh), 6),
        "generation": "frozen answers from the source; latency, tokens and cost are as measured when generated"}}
    out = Path(args.out)
    write_results(new, meta, out)
    f = flips(records, new)
    _write(str(out / "flips.json"), json.dumps(f, ensure_ascii=False, indent=2))
    _write(str(out / "flips.md"), flips_markdown(f, f"Flips: {src_dir.name} → {out.name} (mode {mode})"))
    if any(r.get("judge") for r in new):
        n = export_review(new, out / "human_review_sample.csv", cfg.get("review_sample_size", 24))
        print(f"human review sample: {n} rows -> {out / 'human_review_sample.csv'}")
    print_summary(summarize(new))
    r = meta["rejudge"]
    print(f"{len(new)} frozen answers re-graded (mode {mode}), {f['flipped']} flips, judge calls "
          f"{r['judge_calls']} ({r['judge_calls_billed_now']} billed now, ${r['judge_cost_usd_billed_now']:.4f}), "
          f"{wall}s -> {out}")
    return 0


def cmd_compare(args) -> int:
    records, _ = read_results(Path(args.results))
    d = diff(records, args.baseline, args.candidate)
    reasons = gate(d, args.min_pass_rate, args.max_regressions, not args.allow_critical)
    md = diff_markdown(d, reasons)
    print(md)
    _write(args.markdown, md)
    _write(args.json, json.dumps({**d, "gate_failures": reasons}, ensure_ascii=False, indent=2))
    return 1 if reasons else 0


def _write(path: str | None, text: str) -> None:
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")


def load_runs(dirs: list[str], labels: str | None) -> dict[str, list[dict]]:
    names = labels.split(",") if labels else [Path(d).name for d in dirs]
    if len(names) != len(dirs):
        raise SystemExit("--labels needs one label per run directory")
    return {name: read_results(Path(d))[0] for name, d in zip(names, dirs)}


def cmd_stability(args) -> int:
    s = stability(load_runs(args.runs, args.labels))
    md = stability_markdown(s)
    print(md)
    _write(args.markdown, md)
    _write(args.json, json.dumps(s, ensure_ascii=False, indent=2))
    return 0


def cmd_calibrate(args) -> int:
    try:
        c = calibrate(Path(args.review_csv))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    md = calibration_markdown(c)
    print(md)
    _write(args.json, json.dumps(c, ensure_ascii=False, indent=2))
    _write(args.markdown, md)
    return 0


def cmd_report(args) -> int:
    from .report import adjudication_section, build_report, live_section, refinement_section  # HTML only here

    records, meta = read_results(Path(args.results))
    cfg = load_config(Path(args.config)) if args.config and Path(args.config).exists() else None
    pairs = [p.split(":", 1) for p in args.pair] if args.pair else []
    if not pairs and cfg:
        pairs = [(c["baseline"], c["candidate"]) for c in cfg.get("comparisons", [])]
    datasets = [load_dataset(cfg["_root"] / p) for p in cfg["datasets"]] if cfg else []
    extra = {}
    if args.runs:
        extra["stability"] = stability(load_runs(args.runs, args.run_labels))
    if args.live:
        live_cfg = load_config(Path(args.live_config))
        live_records, live_meta = read_results(Path(args.live))
        history = [(d.name, read_results(d)[0]) for d in sorted((Path(args.live) / "judge-history").glob("*"))
                   if (d / "results.jsonl").exists()]
        extra["live"] = live_section(live_records, live_meta,
                                     [load_dataset(live_cfg["_root"] / p) for p in live_cfg["datasets"]],
                                     live_cfg.get("targets", {}), history)
    if args.calibration:
        extra["calibration"] = json.loads(Path(args.calibration).read_text(encoding="utf-8"))
    if args.before:  # the same frozen answers graded by the previous rules / rubric
        before, _ = read_results(Path(args.before))
        if args.adjudication:
            adj = [json.loads(x) for x in Path(args.adjudication).read_text(encoding="utf-8").splitlines() if x.strip()]
            extra["adjudication"] = adjudication_section(adj, before, records)
        run_dirs = [Path(args.results)] + [Path(d) for d in (args.runs or []) if Path(d) != Path(args.results)]
        flip_files = {d.name: d / "flips.json" for d in run_dirs}
        extra["refinement"] = refinement_section(
            before, records, meta,
            {name: json.loads(f.read_text(encoding="utf-8")) for name, f in flip_files.items() if f.exists()},
            stability(load_runs(args.before_runs, args.run_labels)) if args.before_runs else None,
            extra.get("stability"))
    _write(args.out, build_report(records, meta, pairs, datasets, **extra))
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
    r.add_argument("--run-tag", default="",
                   help="salt for the request cache, e.g. run-2: repeat runs make fresh calls (multi-run stability)")
    r.set_defaults(fn=cmd_run)

    rj = sub.add_parser("rejudge", help="re-grade frozen answers with the current rules and rubric (no generation)")
    rj.add_argument("--source", required=True, help="results.jsonl (or its run directory) with the frozen answers")
    rj.add_argument("--out", required=True, help="new run directory (results, flips.md / flips.json, review CSV)")
    rj.add_argument("--config", default="eval.yaml", help="datasets and judge")
    only = rj.add_mutually_exclusive_group()
    only.add_argument("--rules-only", action="store_true", help="re-run deterministic checks, keep the old judge")
    only.add_argument("--judge-only", action="store_true", help="re-run the judge, keep the old checks")
    rj.set_defaults(fn=cmd_rejudge)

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

    st = sub.add_parser("stability", help="multi-run stability: pass-rate spread and flaky cases across runs")
    st.add_argument("--runs", nargs="+", required=True, help="result directories of repeat runs")
    st.add_argument("--labels", help="comma-separated labels, one per run (default: directory names)")
    st.add_argument("--markdown", help="write the summary here")
    st.add_argument("--json", help="write the full stability data here")
    st.set_defaults(fn=cmd_stability)

    ca = sub.add_parser("calibrate", help="judge vs human agreement, Cohen's kappa and confusion matrix")
    ca.add_argument("--review-csv", required=True, help="review CSV with human_verdict = pass / fail / unsure")
    ca.add_argument("--json", help="write the metrics here (input for `report --calibration`)")
    ca.add_argument("--markdown", help="write the summary here")
    ca.set_defaults(fn=cmd_calibrate)

    h = sub.add_parser("report", help="build the single-file HTML benchmark report")
    h.add_argument("--results", default="results/latest")
    h.add_argument("--config", default="eval.yaml", help="reads `comparisons` when --pair is not given")
    h.add_argument("--pair", action="append", help="baseline:candidate (repeatable)")
    h.add_argument("--runs", nargs="+", help="repeat-run directories for the multi-run stability section")
    h.add_argument("--run-labels", help="comma-separated labels for --runs")
    h.add_argument("--live", help="results directory of a live HttpTarget run")
    h.add_argument("--live-config", default="eval.kb-live.yaml", help="config of the live run (datasets, targets)")
    h.add_argument("--calibration", help="JSON written by `eval-suite calibrate`")
    h.add_argument("--before", help="results directory of the same answers under the previous rules/rubric")
    h.add_argument("--before-runs", nargs="+", help="previous-rubric directories of the repeat runs (stability)")
    h.add_argument("--adjudication", help="JSONL of the multi-model adjudication of the disagreements (needs --before)")
    h.add_argument("--out", default="reports/benchmark-report.html")
    h.set_defaults(fn=cmd_report)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
