from pathlib import Path

import pytest
import yaml

from eval_suite.dataset import DatasetError, load_dataset
from eval_suite.runner import build_messages, load_prompt

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = [yaml.safe_load((ROOT / name).read_text(encoding="utf-8")) for name in ("eval.yaml", "eval.kb-live.yaml")]
PAIRS = [(ROOT / p, ROOT / d) for cfg in CONFIGS for p in cfg["prompts"] for d in cfg["datasets"]]
GOLDEN = [ROOT / d for d in CONFIGS[0]["datasets"]]
LIVE = ROOT / "datasets" / "kb_live_eval.yaml"
BANNED = ("demo", "fake", "mock", "test", "lorem")


def test_every_dataset_and_prompt_is_in_a_config():
    assert {d for _, d in PAIRS} == set((ROOT / "datasets").glob("*.yaml"))
    assert {p for p, _ in PAIRS} == set((ROOT / "prompts").glob("*.yaml"))


@pytest.mark.parametrize("path", GOLDEN + [LIVE], ids=lambda p: p.stem)
def test_sets_are_complete_and_clean(path):
    ds = load_dataset(path)
    assert len(ds.cases) == (8 if path == LIVE else 12)
    assert {c.language for c in ds.cases} == {"zh", "en", "bilingual"}
    assert all(c.reference and c.checks for c in ds.cases)
    text = path.read_text(encoding="utf-8").lower()
    # the live set quotes the target's corpus verbatim ("test reports" is real compliance wording)
    banned = [w for w in BANNED if not (path == LIVE and w == "test")]
    assert not [w for w in banned if w in text], "sample data must read like real business data"


def test_live_set_fits_the_visitor_quota():
    ds = load_dataset(LIVE)
    assert len(ds.cases) <= 9  # the site allows 10 questions per visitor per day
    assert sum(c.category == "refusal_trap" for c in ds.cases) == 2
    for c in ds.cases:  # every citation check verifies against the target's own corpus
        assert all("allowed" in ch for ch in c.checks if ch["type"] == "citations")


@pytest.mark.parametrize("prompt,path", PAIRS, ids=lambda p: p.stem)
def test_every_prompt_renders_every_case(prompt, path):
    pv = load_prompt(prompt)
    ds = load_dataset(path)
    for case in ds.cases:
        system, user = build_messages(pv, ds.name, case)
        assert "{{" not in system["content"] + user["content"]


def test_rag_cases_render_only_retrieved_documents():
    ds = load_dataset(ROOT / "datasets" / "rag_bilingual.yaml")
    case = next(c for c in ds.cases if c.id == "rag-09")
    assert case.context_ids == ["KB-B2B-04", "KB-PRM-08", "KB-RET-01"]
    assert "[KB-PRM-08]" in case.input["documents"] and "[KB-TRV-05]" not in case.input["documents"]


def test_loader_rejects_unknown_documents_and_checks(tmp_path):
    bad_doc = tmp_path / "a.json"
    bad_doc.write_text('{"name": "a", "task": "t", "output_schema": {}, "cases": [{"id": "1", "category": "c",'
                       ' "language": "en", "input": {}, "checks": [], "retrieved": ["NOPE"]}]}')
    with pytest.raises(DatasetError, match="unknown document"):
        load_dataset(bad_doc)
    bad_check = tmp_path / "b.json"
    bad_check.write_text('{"name": "b", "task": "t", "output_schema": {}, "cases": [{"id": "1", "category": "c",'
                         ' "language": "en", "input": {}, "checks": [{"type": "vibes"}]}]}')
    with pytest.raises(DatasetError, match="unknown check type"):
        load_dataset(bad_check)
