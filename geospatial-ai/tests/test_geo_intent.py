"""Contract examples exercise validation, not extraction accuracy or AI ground truth."""

import json
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from geospatial_ai.schemas.geo_intent import (
    GeoIntentSchema,
    IntentField,
    StatedIntent,
    Task,
)

EXAMPLES = json.loads(
    (Path(__file__).parent / "fixtures" / "geo_intent_vi.json").read_text(encoding="utf-8")
)
CASES = EXAMPLES["cases"]
TREES = CASES["trees_unresolved"]


@pytest.mark.parametrize("name", CASES)
def test_labeled_contract_round_trip(name):
    intent = GeoIntentSchema.model_validate(CASES[name])
    assert GeoIntentSchema.model_validate_json(intent.model_dump_json()) == intent


def test_contract_coverage():
    assert EXAMPLES["label_status"] == "unverified_contract_examples"
    assert {case["task"] for case in CASES.values()} == {None, *get_args(Task)}
    assert set(get_args(IntentField)) == {"task", *StatedIntent.model_fields}
    schema = GeoIntentSchema.model_json_schema()
    assert schema["properties"]["schema_version"]["const"] == "1.0"


def test_trees_preserve_request_without_assuming_shade_or_new_locations():
    intent = GeoIntentSchema.model_validate(TREES)
    assert intent.stated.action == "trồng"
    assert intent.stated.entity == "cây"
    assert intent.stated.quantity.value == 50
    assert intent.stated.scope == "QTSC"
    assert intent.stated.goal == "cải thiện trải nghiệm đi bộ"
    assert intent.stated.metric is None
    assert intent.task is None
    issues = {item.field: item for item in intent.clarifications}
    assert issues["metric"].reason == "missing"
    assert issues["task"].assumption and issues["task"].reason == "ambiguous"


def test_request_preserves_time_metric_and_budget_units():
    intent = GeoIntentSchema.model_validate(CASES["charging_stations"])
    assert intent.stated.time_window == "năm 2027"
    assert "10 phút đi bộ" in intent.stated.metric
    assert intent.stated.constraints == ["ngân sách không quá 3 tỷ đồng"]
    assert not intent.clarifications


def test_missing_scope_is_not_filled_from_project_context():
    intent = GeoIntentSchema.model_validate(CASES["missing_scope"])
    assert intent.stated.scope is None
    assert ("scope", "missing") in {(c.field, c.reason) for c in intent.clarifications}


def test_conflict_keeps_both_priorities():
    intent = GeoIntentSchema.model_validate(CASES["conflicting_priorities"])
    assert len(intent.stated.priorities) == 2
    issue, = intent.clarifications
    assert (issue.field, issue.reason) == ("priorities", "conflict")


@pytest.mark.parametrize("value", [True, 0, -1, 1.5, "50", 51])
def test_invalid_or_mismatched_counts(value):
    stated = {**TREES["stated"], "quantity": {"value": value, "quote": "50"}}
    with pytest.raises(ValidationError):
        GeoIntentSchema.model_validate({**TREES, "stated": stated})


@pytest.mark.parametrize("change", [
    {"scope": "   "},
    {"scope": "Hà Nội"},
    {"quantity": {"value": 5, "quote": "5"}},
    {"quantity": {"value": 51, "quote": "50 cây"}},
    {"entity": "ây"},
    {"metric": "diện tích bóng mát"},
    {"constraints": ["ngân sách 1 tỷ đồng"]},
    {"priorities": ["ưu tiên giảm chi phí"]},
    {"assumption": "Tìm vị trí mới"},
])
def test_invalid_or_unsupported_stated_values(change):
    with pytest.raises(ValidationError):
        GeoIntentSchema.model_validate({**TREES, "stated": {**TREES["stated"], **change}})


@pytest.mark.parametrize("change", [
    {"schema_version": "2.0"},
    {"task": "other"},
    {"utterance": " "},
    {"workflow": []},
    {"clarifications": []},
    {"task": "evaluate_proposal"},
    {"clarifications": TREES["clarifications"] * 2},
    {"clarifications": [*TREES["clarifications"], {"field": "scope", "reason": "missing"}]},
    {"clarifications": [*TREES["clarifications"], {"field": "nonsense", "reason": "missing"}]},
])
def test_contract_rejects_invalid_or_inconsistent_intent(change):
    with pytest.raises(ValidationError):
        GeoIntentSchema.model_validate({**TREES, **change})
