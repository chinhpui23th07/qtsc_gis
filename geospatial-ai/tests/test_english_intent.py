"""English behavior tests. These examples are not human-reviewed evaluation data."""

import json

import pytest

from evaluation.baselines.keyword import keyword_baseline
from evaluation.benchmarks.intent_en import (
    BANK, FIXTURES, Case, audit, development_inputs, read_cases, similarity_flags,
)
from evaluation.metrics.intent import score
from experiments.intent_dev import diagnostics, evaluate
from geospatial_ai.agents.intent import clarify, next_question, parse_intent, parse_with_model
from geospatial_ai.schemas.geo_intent import GeoIntentSchema


def examples():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"]


def test_english_bank_is_separate_and_unscored():
    dev, reserved = read_cases(BANK / "dev.jsonl"), read_cases(BANK / "holdout.jsonl")
    report = audit(dev, reserved)
    assert report["dev"]["questions"] == 120
    assert report["holdout"]["questions"] == 12
    assert report["dev"]["coverage"]["DIS"] == report["dev"]["coverage"]["OPT"] == 30
    assert similarity_flags(dev, reserved)["cross_split_count"] == 0
    inputs = development_inputs()
    assert inputs == [(c.id, c.utterance) for c in dev]
    document = (BANK / "QUESTIONS.md").read_text(encoding="utf-8")
    assert all(text in document for _, text in inputs)
    with pytest.raises(ValueError, match="Unverified"):
        audit(dev, reserved, require_reviewed=True)
    with pytest.raises(ValueError, match="Human-reviewed"):
        score(dev, {})
    for parser in (keyword_baseline, parse_intent):
        assert diagnostics(evaluate(parser, inputs))["valid"] == len(inputs)


def test_two_turns_preserve_tree_request():
    initial = parse_intent(examples()["trees_unresolved"]["utterance"])
    assert initial.task is None and initial.stated.metric is None
    assert "find new locations" in next_question(initial)
    second = clarify(initial, "task", "Find new locations")
    assert second.task == "spatial_optimization"
    assert "criterion" in next_question(second)
    final = clarify(second, "metric", "Shaded sidewalk area")
    assert final.stated.goal == "improve the walking experience"
    assert final.stated.quantity.value == 50
    assert final.stated.scope == "QTSC"
    assert final.stated.entity == "trees"
    assert final.stated.metric == "Shaded sidewalk area"
    assert next_question(final) is None
    assert len(initial.clarifications) == 2
    assert GeoIntentSchema.model_validate_json(final.model_dump_json()) == final
    assert clarify(initial, "task", "Evaluate a proposal").task == "evaluate_proposal"


def test_follow_up_must_target_an_unresolved_field():
    initial = parse_intent("Find sites for two charging stations to minimize cable length.")
    assert initial.stated.scope is None
    assert "area" in next_question(initial)
    with pytest.raises(ValueError):
        clarify(initial, "quantity", "7")
    with pytest.raises(ValueError):
        clarify(initial, "scope", "  ")
    resolved = clarify(initial, "scope", "District East")
    assert resolved.stated.scope == "District East"
    assert resolved.stated.quantity.value == 2
    assert resolved.stated.quantity.quote == "two"
    assert resolved.stated.metric == "cable length"
    assert not resolved.clarifications


def test_conflicting_count_is_not_silently_resolved():
    intent = parse_intent("Choose exactly four benches but at most three sites in Zone A.")
    assert intent.clarifications[0].reason == "conflict"
    assert "conflict" in next_question(intent)
    with pytest.raises(ValueError):
        clarify(intent, "quantity", "4")
    updated = clarify(intent, "quantity", "three")
    assert updated.stated.quantity.value == 3
    assert updated.stated.constraints == ["at most three sites"]
    assert intent.stated.quantity.value == 4


@pytest.mark.parametrize(("text", "task"), [
    ("List current utility poles inside water easements at QTSC.", "discover_insights"),
    ("Would the proposed utility pole at P08 hit a buried cable?", "evaluate_proposal"),
    ("Can I install a pole at P08 if there are underground cables?", "evaluate_proposal"),
    ("Find the nearest alternative site for a pole in Zone C.", "spatial_optimization"),
])
def test_pole_tasks(text, task):
    intent = parse_intent(text)
    assert intent.task == task
    assert intent.stated.quantity is None


@pytest.mark.parametrize("limit", ["more than twice", "at least twice"])
def test_threshold_is_not_an_object_count(limit):
    intent = parse_intent(f"Which roads at QTSC flooded {limit} in Q1 2026?")
    assert limit in intent.stated.constraints
    assert intent.stated.time_window == "Q1 2026"
    assert intent.stated.quantity is None


def test_preserve_budget_without_inferring_a_count():
    intent = parse_intent("Choose routes in River Park with a budget of at most 500 million VND.",
                          places=("River Park",))
    assert intent.stated.scope == "River Park"
    assert intent.stated.quantity is None
    assert "at most 500 million VND" in intent.stated.constraints


def test_three_weighted_criteria_and_conflicting_pair():
    valid = parse_intent("Score plot C3 using weights of 30%, 30% and 40%.")
    assert not valid.clarifications
    invalid = parse_intent("Score plot C3 using weights of 75% and 40%.")
    assert [(q.field, q.reason) for q in invalid.clarifications] == [("constraints", "conflict")]


def test_alternative_keeps_the_subject_and_scope():
    intent = parse_intent(
        "If P99 conflicts with a buried cable, find an alternative site for the utility pole "
        "on the same sidewalk at QTSC, outside the cable easement."
    )
    assert intent.task == "spatial_optimization"
    assert intent.stated.entity == "utility pole"
    assert intent.stated.scope == "QTSC"
    assert "outside the cable easement" in intent.stated.constraints


@pytest.mark.parametrize("text", [
    "Where would planting more trees increase shade in Zone G?",
    "Of the planned trees in Zone G, which need review?",
])
def test_evaluate_change_in_a_question(text):
    assert parse_intent(text).task == "evaluate_proposal"


def test_generate_only_receives_the_question_instructions_and_schema():
    example = examples()["new_locations"]

    def fake_generate(instruction, question, schema):
        assert "English" in instruction and question == example["utterance"]
        assert schema["title"] == "GeoIntentSchema"
        return json.dumps(example)

    assert parse_with_model(example["utterance"], fake_generate).stated.quantity.value == 6
    with pytest.raises(ValueError, match="changed the source"):
        parse_with_model("List all roads.", lambda *_: json.dumps(example))
    with pytest.raises(ValueError):
        parse_with_model("List all roads.", lambda *_: "{}")


def test_numeric_word_mismatch_in_generated_response():
    text = "Choose two benches in Zone C"
    bad = dict(utterance=text, task="spatial_optimization",
               stated={"quantity": {"quote": "two", "value": 9}})
    with pytest.raises(ValueError, match="changed the stated count"):
        parse_with_model(text, lambda *_: json.dumps(bad))


def test_metric_arithmetic_counts_missing_outputs():
    # Fabricated review metadata exists only in memory to test arithmetic.
    records, outputs = [], {}
    for case_id, phrase in (("Xa", "List trees"), ("Xb", "Show trees")):
        text = phrase + " within 5 m"
        reference = GeoIntentSchema(
            utterance=text, task="discover_insights",
            stated={"entity": "trees", "constraints": ["within 5 m"]},
            clarifications=[{"field": "scope", "reason": "missing"}],
        )
        records.append(Case(
            id=case_id, family="X", utterance=text, challenge="paraphrase", source="synthetic",
            status="verified", review=dict(source="human_annotation", reviewed_by="test-only",
                reviewed_on="2026-12-15", evidence_ref="arithmetic-test-only", reference=reference),
        ))
        outputs[case_id] = reference
    assert score(records, outputs)["pair_consistency"]["value"] == 1
    outputs["Xb"] = None
    result = score(records, outputs)
    assert result["valid"]["value"] == result["task_accuracy"]["value"] == 0.5
    assert result["parameters_f1"]["value"] == result["clarifications_f1"]["value"] == 2 / 3
    assert result["pair_consistency"]["value"] == 0
    assert result["quantity_or_unit_errors"] == 1
