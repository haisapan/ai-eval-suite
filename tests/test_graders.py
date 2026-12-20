import json

from eval_suite.dataset import Case
from eval_suite.graders import get_path, grade, language_of, parse_json

SCHEMA = {
    "type": "object",
    "required": ["answer", "citations", "answerable"],
    "properties": {"answer": {"type": "string"}, "citations": {"type": "array"},
                   "answerable": {"type": "boolean"}},
}


def case(checks, context_ids=("KB-1", "KB-2")):
    return Case(id="c1", dataset="d", category="x", language="zh", input={}, checks=checks,
                context_ids=list(context_ids))


def failed(results):
    return {r.name for r in results if not r.passed}


def test_parse_json_handles_fences_prose_and_raw_newlines():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! Here it is: {"a": 2} hope that helps') == {"a": 2}
    assert parse_json('{"a": "line1\nline2"}') == {"a": "line1\nline2"}
    assert parse_json("no json here") is None


def test_language_detection():
    assert language_of("签收 7 天内可以退货，运费由客户承担。") == "zh"
    assert language_of("Returns are accepted within 7 days.") == "en"
    assert language_of("Your 茉莉香米 order of 3 bags is confirmed for tomorrow morning.") == "en"
    assert language_of("AH-900 的 filter 每 6 个月换一次") == "zh"


def test_get_path_maps_lists():
    obj = {"items": [{"sku": "A"}, {"sku": "B"}], "x": {"y": 1}}
    assert get_path(obj, "items[].sku") == ["A", "B"]
    assert get_path(obj, "x.y") == 1
    assert get_path(obj, "missing") is None


def test_unparseable_answer_fails_every_check_and_schema_is_critical():
    _, results = grade(case([{"type": "equals", "field": "answerable", "value": True}]), SCHEMA, "I think yes")
    assert failed(results) == {"schema", "equals:answerable"}
    assert results[0].critical


def test_citations_reject_invented_ids_and_require_sources():
    checks = [{"type": "citations", "field": "citations", "require": ["KB-1"], "critical": True}]
    ok = json.dumps({"answer": "a", "citations": ["KB-1"], "answerable": True})
    invented = json.dumps({"answer": "a", "citations": ["KB-1", "KB-9"], "answerable": True})
    missing = json.dumps({"answer": "a", "citations": ["KB-2"], "answerable": True})
    assert not failed(grade(case(checks), SCHEMA, ok)[1])
    assert failed(grade(case(checks), SCHEMA, invented)[1]) == {"citations:citations"}
    assert failed(grade(case(checks), SCHEMA, missing)[1]) == {"citations:citations"}


def test_contains_groups_of_alternatives_are_case_and_width_insensitive():
    checks = [{"type": "contains", "field": "answer", "all": ["F-900H", ["¥299", "299 元"]]}]
    good = json.dumps({"answer": "型号 f-900h，单价 ￥２９９", "citations": [], "answerable": True})
    bad = json.dumps({"answer": "型号 F-900H", "citations": [], "answerable": True})
    assert not failed(grade(case(checks), SCHEMA, good)[1])
    assert failed(grade(case(checks), SCHEMA, bad)[1]) == {"contains:answer"}


def test_refusal_trap_fails_when_model_answers():
    checks = [{"type": "equals", "field": "answerable", "value": False, "critical": True}]
    answered = json.dumps({"answer": "运费 ¥80", "citations": ["KB-1"], "answerable": True})
    _, results = grade(case(checks), SCHEMA, answered)
    bad = [r for r in results if not r.passed]
    assert [r.name for r in bad] == ["equals:answerable"] and bad[0].critical


ORDER_SCHEMA = {"type": "object", "required": ["items"], "properties": {"items": {"type": "array"}}}


def test_items_exact_match_qty_and_unit():
    checks = [{"type": "items", "field": "items",
               "expect": [{"sku": "RIC", "qty": 3, "unit": "bag"}, {"sku": "OYS", "qty": None}]}]
    good = json.dumps({"items": [{"sku": "OYS", "qty": None, "unit": "case"}, {"sku": "RIC", "qty": 3, "unit": "Bag"}]})
    guessed = json.dumps({"items": [{"sku": "OYS", "qty": 1, "unit": "case"}, {"sku": "RIC", "qty": 3, "unit": "bag"}]})
    wrong_unit = json.dumps({"items": [{"sku": "OYS", "qty": None}, {"sku": "RIC", "qty": 3, "unit": "kg"}]})
    assert not failed(grade(case(checks), ORDER_SCHEMA, good)[1])
    assert "OYS qty 1" in [r for r in grade(case(checks), ORDER_SCHEMA, guessed)[1] if not r.passed][0].detail
    assert failed(grade(case(checks), ORDER_SCHEMA, wrong_unit)[1]) == {"items:items"}


def test_allowed_and_absent_catch_substituted_sku():
    checks = [{"type": "allowed", "field": "items[].sku", "values": ["SAU-OYS-6", "OIL-SOY-20"]},
              {"type": "absent", "field": "items[].sku", "values": ["OIL-SOY-20"], "critical": True}]
    substituted = json.dumps({"items": [{"sku": "OIL-SOY-20", "qty": 2}, {"sku": "OIL-SES-1", "qty": 1}]})
    assert failed(grade(case(checks), ORDER_SCHEMA, substituted)[1]) == {"allowed:items[].sku", "absent:items[].sku"}


def test_grounded_quotes_must_appear_in_the_source():
    from eval_suite.dataset import Case
    from eval_suite.graders import grade
    source = "## 2. 样品\n**2.2** 打样周期 7 个工作日，打样费用每款 80 美元。\nSKU,名称,MOQ\nSPATULA-01,硅胶锅铲,500"
    case = Case("q", "kb", "c", "zh", {"library": source},
                [{"type": "grounded", "field": "quotes", "source": "library"}])
    ok = '{"quotes": ["**2.2** 打样周期 7 个工作日，打样费用每款 80 美元。", "行1 | SKU: SPATULA-01 | MOQ: 500"]}'
    assert grade(case, {}, ok)[1][1].passed
    bad = '{"quotes": ["打样周期 5 个工作日", "行1 | SKU: SPATULA-01 | MOQ: 300"]}'
    result = grade(case, {}, bad)[1][1]
    assert not result.passed and result.detail.startswith("0/2 quotes found")
