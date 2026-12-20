"""--run-tag cache salting, multi-run stability, and judge calibration against human verdicts."""

import asyncio
import csv
import json

import httpx
import pytest

from eval_suite.cli import main
from eval_suite.compare import stability, stability_markdown
from eval_suite.judge import REVIEW_COLUMNS, calibrate, calibration_markdown, cohen_kappa, review_sample
from eval_suite.runner import run_eval
from test_pipeline import DS, PROMPTS, ScriptedTransport, spec


def run(monkeypatch, tmp_path, transport, run_tag=""):
    monkeypatch.setenv("TEST_LLM_KEY", "k")

    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            return await run_eval([DS], PROMPTS, [spec("m1")], spec("judge"), tmp_path / "cache", 4, client,
                                  run_tag=run_tag)
    return asyncio.run(go())


def test_run_tag_salts_the_cache_and_is_recorded(monkeypatch, tmp_path):
    first = ScriptedTransport()
    records, meta = run(monkeypatch, tmp_path, first)
    assert first.calls == 8 and meta["run_tag"] == "" and meta["engine_version"]
    tagged = ScriptedTransport()
    records2, meta2 = run(monkeypatch, tmp_path, tagged, run_tag="run-2")
    assert tagged.calls == 8 and not any(r["cached"] for r in records2)  # fresh calls, not replays
    assert meta2["run_tag"] == "run-2" and all(r["run_tag"] == "run-2" for r in records2)
    assert {r["engine_version"] for r in records2} == {meta2["engine_version"]}
    resumed = ScriptedTransport()
    run(monkeypatch, tmp_path, resumed, run_tag="run-2")
    untagged = ScriptedTransport()
    run(monkeypatch, tmp_path, untagged)
    assert resumed.calls == 0 and untagged.calls == 0  # each tag resumes from its own cache


def rec(variant, case, passed):
    return {"variant": variant, "dataset": "kb", "case_id": case, "passed": passed}


def test_stability_summary_and_flaky_cases():
    runs = {
        "run-1": [rec("m@v1", "a", True), rec("m@v1", "b", True), rec("m@v1", "c", False), rec("m@v1", "d", True)],
        "run-2": [rec("m@v1", "a", True), rec("m@v1", "b", False), rec("m@v1", "c", False), rec("m@v1", "d", True)],
        "run-3": [rec("m@v1", "a", True), rec("m@v1", "b", True), rec("m@v1", "c", False)],  # d missing
    }
    s = stability(runs)["variants"]["m@v1"]
    assert s["cases"] == 3 and s["pass_rates"] == {"run-1": 0.6667, "run-2": 0.3333, "run-3": 0.6667}
    assert (s["min"], s["max"], s["spread"], s["mean"]) == (0.3333, 0.6667, 0.3334, 0.5556)
    assert (s["always_pass"], s["always_fail"]) == (1, 1)
    assert s["flaky"] == [{"dataset": "kb", "case_id": "b", "results": [True, False, True]}]
    md = stability_markdown(stability(runs))
    assert "| m@v1 | 66.7% | 33.3% | 66.7% |" in md and "kb/b (PFP)" in md


def test_cohen_kappa():
    assert cohen_kappa(0, 0, 0, 0) is None
    assert cohen_kappa(5, 0, 5, 0) == 1.0
    assert cohen_kappa(2, 0, 0, 0) is None  # one class only: chance agreement is 1
    assert cohen_kappa(20, 5, 10, 5) == pytest.approx(0.4667, abs=1e-4)  # po .75, pe .53125


def write_review(path, verdicts):
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, REVIEW_COLUMNS)
        w.writeheader()
        for i, (det, judge, human) in enumerate(verdicts):
            w.writerow({"variant": "m@v", "dataset": "kb", "case_id": f"c{i}", "deterministic_pass": det,
                        "judge_pass": judge, "human_verdict": human, "human_notes": f"note {i}"})


def test_calibrate_confusion_kappa_and_reasons(tmp_path):
    path = tmp_path / "review.csv"
    write_review(path, [("True", "False", "pass"), ("False", "True", "fail"), ("True", "True", "pass"),
                        ("False", "False", "fail"), ("True", "False", "unsure"), ("True", "False", "")])
    c = calibrate(path)
    assert (c["rows"], c["reviewed"], c["unsure"], c["blank"]) == (6, 4, 1, 1)
    assert c["judge"]["confusion"] == {"tp": 1, "fp": 1, "tn": 1, "fn": 1} and c["judge"]["agreement"] == 0.5
    assert c["judge"]["kappa"] == 0.0
    assert c["rules"]["agreement"] == 1.0 and c["rules"]["kappa"] == 1.0
    assert c["disagreement_summary"] == {"judge_too_strict": 1, "judge_too_lenient": 1, "by_dataset": {"kb": 2}}
    assert "| LLM judge | 50.0% | 0.000 | 1 | 1 | 1 | 1 |" in calibration_markdown(c)

    write_review(path, [("True", "False", "maybe")])
    with pytest.raises(ValueError, match="maybe"):
        calibrate(path)


def test_calibrate_cli_with_no_verdicts_yet(tmp_path, capsys):
    path, out = tmp_path / "review.csv", tmp_path / "calibration.json"
    write_review(path, [("True", "False", ""), ("False", "True", "")])
    assert main(["calibrate", "--review-csv", str(path), "--json", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["reviewed"] == 0 and data["judge"]["kappa"] is None
    assert "not yet reviewed" in capsys.readouterr().out


def test_review_sample_keeps_every_disagreement():
    judged = [{"det_pass": i % 2 == 0, "judge": {"passed": True}} for i in range(10)]
    assert len(review_sample(judged, size=2)) == 5  # all 5 disagreements, even above `size`
