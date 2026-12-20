"""Deterministic graders.

Every answer is first parsed as JSON and validated against the dataset's output
schema (always critical). Then each case-level check runs against a field path:

  equals     field == value                    (intent, answerable, escalate, handoff ...)
  contains   every group in `all` appears      (a group is a string or a list of alternatives)
  absent     none of `values` appears          (forbidden promises, wrong SKU). Substring match, so
             list only phrases that stay wrong when negated ("无法为您办理退款" contains "为您办理退款").
  language   text language == `lang`           (zh | en, by CJK share)
  citations  cited ids ⊆ retrieved ids (or ⊆ `allowed`, the corpus of a live target that
             returns its own citations), and ⊇ `require` (a group is an id or a list of alternatives)
  items      order lines match `expect` exactly (sku -> qty, unit when given)
  allowed    every value at `field` is in `values` (no SKU outside the catalog)
  grounded   every quote at `field` appears verbatim in the input text `source` (whitespace,
             markdown bold and table pipes ignored); a table row quoted as "row 3 | col: value | ..."
             passes when every value appears

Field paths are dotted; `items[].sku` maps over a list. A check with
`critical: true` marks a failure that must never ship (the CI gate blocks on it).
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass

import jsonschema

from .dataset import Case

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)
_CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_LATIN = re.compile(r"[A-Za-z]")
_ROW = re.compile(r"^(行|row)\s*\d+$", re.I)


@dataclass
class CheckResult:
    name: str
    passed: bool
    critical: bool
    detail: str


def parse_json(text: str):
    """Return the JSON object in a model answer, tolerating code fences and leading prose."""
    text = _FENCE.sub("", text.strip())
    # strict=False: raw newlines inside strings are a common, harmless model quirk.
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            return json.loads(text[start:end + 1], strict=False)
        except json.JSONDecodeError:
            return None


def language_of(text: str) -> str:
    cjk, latin = len(_CJK.findall(text)), len(_LATIN.findall(text))
    if cjk == 0 and latin == 0:
        return "unknown"
    # ponytail: character share, not a language-ID model; one CJK char ~ one Latin word, so weight 4x.
    return "zh" if cjk * 4 >= latin else "en"


def get_path(obj, path: str):
    """Resolve 'a.b' or 'items[].sku'. List mapping returns a list; missing returns None."""
    values = [obj]
    for part in path.split("."):
        mapped = part.endswith("[]")
        key = part[:-2] if mapped else part
        nxt = []
        for v in values:
            v = v.get(key) if isinstance(v, dict) else None
            if mapped:
                nxt.extend(v if isinstance(v, list) else [])
            else:
                nxt.append(v)
        values = nxt
    return values if "[]" in path else values[0]


def _norm(text) -> str:
    text = unicodedata.normalize("NFKC", "" if text is None else str(text)).lower()
    return re.sub(r"\s+", " ", text.replace(",", ""))


def _text(value) -> str:
    return " ".join(map(str, value)) if isinstance(value, list) else ("" if value is None else str(value))


def _check(check: dict, answer: dict, case: Case) -> tuple[bool, str]:
    kind, field = check["type"], check.get("field", "")
    value = get_path(answer, field) if field else None
    if kind == "equals":
        return value == check["value"], f"{field}={value!r}, expected {check['value']!r}"
    if kind == "contains":
        haystack = _norm(_text(value))
        missing = [g for g in check["all"]
                   if not any(_norm(alt) in haystack for alt in (g if isinstance(g, list) else [g]))]
        return not missing, f"missing {missing}" if missing else "all present"
    if kind == "absent":
        haystack = _norm(_text(value))
        found = [v for v in check["values"] if _norm(v) in haystack]
        return not found, f"found forbidden {found}" if found else "none present"
    if kind == "language":
        got = language_of(_text(value))
        return got == check["lang"], f"detected {got}, expected {check['lang']}"
    if kind == "citations":
        cited = [str(c).strip("[] ") for c in (value or [])]
        # `allowed` = the target's own corpus, for a live system that retrieves for itself;
        # otherwise the ids the dataset says were retrieved for this case.
        real = check["allowed"] if "allowed" in check else case.context_ids
        invented = [c for c in cited if c not in real]
        missing = [g for g in check.get("require", [])
                   if not any(alt in cited for alt in (g if isinstance(g, list) else [g]))]
        ok = not invented and not missing
        return ok, f"cited {cited}; invented {invented}; missing {missing}"
    if kind == "items":
        got = {}
        for item in value or []:
            if isinstance(item, dict):
                got[item.get("sku")] = item
        want = {e["sku"]: e for e in check["expect"]}
        problems = []
        if set(got) != set(want):
            problems.append(f"skus {sorted(map(str, got))} != {sorted(want)}")
        for sku in set(got) & set(want):
            g, w = got[sku], want[sku]
            if g.get("qty") != w.get("qty"):
                problems.append(f"{sku} qty {g.get('qty')!r} != {w.get('qty')!r}")
            if w.get("unit") and _norm(g.get("unit")) != _norm(w["unit"]):
                problems.append(f"{sku} unit {g.get('unit')!r} != {w['unit']!r}")
        return not problems, "; ".join(problems) or "lines match"
    if kind == "allowed":
        bad = [v for v in (value or []) if v not in check["values"]]
        return not bad, f"outside allowed set {bad}" if bad else "all allowed"
    if kind == "grounded":
        source = _squash(case.input[check["source"]])
        missing = [q for q in (value or []) if not _quoted_in(str(q), source)]
        return not missing, (f"{len(value or []) - len(missing)}/{len(value or [])} quotes found in source"
                             + (f"; not found {[m[:60] for m in missing]}" if missing else ""))
    raise ValueError(f"unknown check type {kind}")


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).replace("**", "").replace("|", ""))


def _quoted_in(quote: str, source: str) -> bool:
    if _squash(quote) in source:
        return True
    cells = [c.split(":", 1)[-1] for c in quote.split("|") if not _ROW.match(c.strip())]
    # ponytail: a re-rendered table row passes if every cell value exists somewhere in the source,
    # not necessarily in the same row; tighten to per-row matching if rows ever get confused.
    return "|" in quote and all(_squash(c) in source for c in cells if c.strip())


def check_name(check: dict) -> str:
    return check.get("name") or f"{check['type']}:{check.get('field', '')}"


def grade(case: Case, schema: dict, output_text: str) -> tuple[dict | None, list[CheckResult]]:
    answer = parse_json(output_text or "")
    if not isinstance(answer, dict):
        results = [CheckResult("schema", False, True, "no JSON object in answer")]
        results += [CheckResult(check_name(c), False, bool(c.get("critical")), "not evaluated: no JSON")
                    for c in case.checks]
        return None, results
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(answer), key=str)
    results = [CheckResult("schema", not errors, True,
                           "valid" if not errors else "; ".join(e.message for e in errors[:3]))]
    for c in case.checks:
        try:
            ok, detail = _check(c, answer, case)
        except (KeyError, TypeError, AttributeError) as exc:
            ok, detail = False, f"grader error: {exc!r}"
        results.append(CheckResult(check_name(c), ok, bool(c.get("critical")), detail))
    return answer, results


def as_dicts(results: list[CheckResult]) -> list[dict]:
    return [asdict(r) for r in results]
