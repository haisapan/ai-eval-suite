"""Golden-set loading.

A dataset file (YAML or JSON) holds:
  name, task            -- task description shown to the judge
  output_schema         -- JSON Schema every model answer must satisfy
  documents             -- optional knowledge base: [{id, title, text}]
  shared                -- optional text blocks visible to every case (catalogs, directories)
  cases                 -- [{id, category, language, input, retrieved?, expected?, checks, tags?, reference?}]

`retrieved` lists document ids that the retrieval step returned for the case; the
loader renders them into the `documents` template variable and remembers the ids
so the citation grader can tell real citations from invented ones.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

LANGUAGES = {"zh", "en", "bilingual"}
CHECK_TYPES = {"equals", "contains", "absent", "language", "citations", "items", "allowed", "grounded"}


@dataclass
class Case:
    id: str
    dataset: str
    category: str
    language: str
    input: dict
    checks: list[dict]
    expected: dict = field(default_factory=dict)
    context_ids: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    reference: str = ""


@dataclass
class Dataset:
    name: str
    task: str
    output_schema: dict
    cases: list[Case]


class DatasetError(ValueError):
    pass


def _read(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)


def render_documents(docs: dict, ids: list[str]) -> str:
    return "\n\n".join(f"[{i}] {docs[i]['title']}\n{docs[i]['text'].strip()}" for i in ids)


def load_dataset(path: str | Path) -> Dataset:
    path = Path(path)
    raw = _read(path)
    for key in ("name", "task", "output_schema", "cases"):
        if key not in raw:
            raise DatasetError(f"{path.name}: missing top-level key '{key}'")
    docs = {d["id"]: d for d in raw.get("documents", [])}
    shared = {k: str(v).strip() for k, v in (raw.get("shared") or {}).items()}
    cases, seen = [], set()
    for c in raw["cases"]:
        where = f"{path.name}:{c.get('id', '?')}"
        for key in ("id", "category", "language", "input", "checks"):
            if key not in c:
                raise DatasetError(f"{where}: missing '{key}'")
        if c["id"] in seen:
            raise DatasetError(f"{where}: duplicate case id")
        seen.add(c["id"])
        if c["language"] not in LANGUAGES:
            raise DatasetError(f"{where}: language must be one of {sorted(LANGUAGES)}")
        for check in c["checks"]:
            if check.get("type") not in CHECK_TYPES:
                raise DatasetError(f"{where}: unknown check type {check.get('type')!r}")
        retrieved = c.get("retrieved", [])
        missing = [i for i in retrieved if i not in docs]
        if missing:
            raise DatasetError(f"{where}: unknown document ids {missing}")
        variables = {**shared, **{k: str(v).strip() for k, v in c["input"].items()}}
        if retrieved:
            variables["documents"] = render_documents(docs, retrieved)
        cases.append(Case(
            id=c["id"], dataset=raw["name"], category=c["category"], language=c["language"],
            input=variables, checks=c["checks"], expected=c.get("expected", {}),
            context_ids=list(retrieved), tags=c.get("tags", []), reference=c.get("reference", "").strip(),
        ))
    return Dataset(name=raw["name"], task=raw["task"].strip(), output_schema=raw["output_schema"], cases=cases)
