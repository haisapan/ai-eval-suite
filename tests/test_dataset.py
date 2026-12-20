from pathlib import Path

import pytest

from eval_suite.dataset import DatasetError, load_dataset
from eval_suite.runner import build_messages, load_prompt

ROOT = Path(__file__).resolve().parents[1]
DATASETS = sorted((ROOT / "datasets").glob("*.yaml"))
PROMPTS = sorted((ROOT / "prompts").glob("*.yaml"))
BANNED = ("demo", "fake", "mock", "test", "lorem")


@pytest.mark.parametrize("path", DATASETS, ids=lambda p: p.stem)
def test_golden_sets_are_complete_and_clean(path):
    ds = load_dataset(path)
    assert len(ds.cases) == 12
    assert {c.language for c in ds.cases} == {"zh", "en", "bilingual"}
    assert all(c.reference and c.checks for c in ds.cases)
    text = path.read_text(encoding="utf-8").lower()
    assert not [w for w in BANNED if w in text], "sample data must read like real business data"


@pytest.mark.parametrize("prompt", PROMPTS, ids=lambda p: p.stem)
def test_every_prompt_renders_every_case(prompt):
    pv = load_prompt(prompt)
    for path in DATASETS:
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
