"""T23a contract and interaction checks. No reference GIS results are inferred."""

import pytest
from pydantic import ValidationError

from evaluation.benchmarks.intent_en import development_inputs
from geospatial_ai.agents.goals import answer_goal, decompose_goal, goal_question
from geospatial_ai.agents.intent import parse_intent
from geospatial_ai.schemas.goal import GoalDecomposition

REQUEST = "I want to plant 50 trees at QTSC to improve the walking experience."


def start():
    return answer_goal(decompose_goal(parse_intent(REQUEST)), "task", "Find new locations")


def test_goal_has_two_choices_and_no_invented_metric():
    intent = parse_intent(REQUEST)
    initial = decompose_goal(intent)
    assert "find new locations" in goal_question(initial)
    goal = start()
    assert goal.primary_metric is None and goal.selected_quote is None
    assert goal.intent.stated.metric is None
    area, people = goal.options
    assert (area.unit, area.time_basis) == ("m²", "instant")
    assert (people.unit, people.time_basis) == ("person-minutes", "interval")
    assert set(area.required_data) < set(people.required_data)
    assert any("Pedestrian occupancy" in d for d in people.required_data)
    assert "shaded sidewalk area" in goal_question(goal)
    assert "shaded person-minutes" in goal_question(goal)
    assert intent.task is None


@pytest.mark.parametrize(("answer", "when", "key"), [
    ("Shaded sidewalk area", "noon on June 1, 2030", "shaded_area"),
    ("Shaded person-minutes", "11:00 to 14:00 on 2030-06-01", "shaded_person_minutes"),
])
def test_metric_and_time_followups_preserve_request(answer, when, key):
    choice = answer_goal(start(), "metric", answer)
    assert choice.selected.key == key
    assert choice.selected_quote == answer
    assert choice.intent.stated.time_window is None
    assert "time" in goal_question(choice)
    state = GoalDecomposition.model_validate_json(choice.model_dump_json())
    final = answer_goal(state, "time_window", when)
    assert goal_question(final) is None
    assert final.intent.stated.time_window == when
    assert final.intent.stated.scope == "QTSC"
    assert final.intent.stated.quantity.value == 50
    assert final.intent.stated.goal == "improve the walking experience"
    assert final.intent.task == "spatial_optimization"
    assert choice.intent.stated.time_window is None


@pytest.mark.parametrize("answer", [
    "", "Both", "Not shaded sidewalk area", "shaded sidewalk area or shaded person-minutes",
    "construction cost", "Choose for me",
])
def test_ambiguous_or_unsupported_answer_keeps_decision_open(answer):
    goal = start()
    with pytest.raises(ValueError):
        answer_goal(goal, "metric", answer)
    assert goal.selected is None


@pytest.mark.parametrize("when", [
    "noon on June 1, 2030", "11:00 to 10:00 on 2030-06-01",
    "11:00 to 11:00 on 2030-06-01", "09:00 to 12:00 on 2030-02-30", "tomorrow",
])
def test_person_minutes_requires_a_positive_dated_window(when):
    goal = answer_goal(start(), "metric", "shaded_person_minutes")
    with pytest.raises(ValueError, match="valid date"):
        answer_goal(goal, "time_window", when)


def test_explicit_metric_and_time_are_retained():
    question = ("Choose 50 tree planting sites at QTSC to maximize shaded sidewalk area "
                "at noon on June 1, 2030.")
    result = decompose_goal(parse_intent(question))
    assert result.primary_metric == "shaded_area"
    assert result.intent.stated.time_window == "at noon on June 1, 2030"
    assert goal_question(result) is None


def test_two_stated_measures_do_not_imply_a_priority():
    question = ("Choose tree planting sites at QTSC to maximize shaded sidewalk area "
                "and shaded person-minutes.")
    result = decompose_goal(parse_intent(question))
    assert result.primary_metric is None
    assert result.intent.clarifications[0].field == "priorities"
    selected = answer_goal(result, "priorities", "Shaded person-minutes")
    assert selected.intent.stated.metric == "Shaded person-minutes"
    assert selected.selected.time_basis == "interval"


@pytest.mark.parametrize("question", [
    "Find sites at QTSC to improve pedestrian comfort, not shaded sidewalk area.",
    "Should we measure shaded sidewalk area to improve walking at QTSC?",
    "We have shaded sidewalk area data. Find sites to improve pedestrian comfort at QTSC.",
])
def test_mentioning_a_metric_does_not_confirm_it(question):
    result = decompose_goal(parse_intent(question))
    assert result.selected is None
    assert goal_question(result)


def test_conflicting_objectives_need_an_explicit_decision():
    question = ("Choose one charging station in Zone C. Lowest cost is the only priority. "
                "Serving the most cars is the only priority.")
    state = decompose_goal(parse_intent(question))
    assert state.primary_metric is None
    assert "conflict" in goal_question(state)
    assert {m.key for m in state.options} == {"vehicles_served", "construction_cost"}
    assert answer_goal(state, "priorities", "Construction cost").selected.direction == "minimize"


def test_access_differs_from_charging_demand():
    goal = decompose_goal(parse_intent("Choose EV chargers at QTSC to improve access."))
    assert {m.unit for m in goal.options} == {"people", "sessions"}
    assert goal.primary_metric is None
    assert goal.intent.clarifications[0].field == "metric"


def test_unrelated_requests_keep_parser_behavior():
    intent = parse_intent("Find sites for 2 charging stations to minimize cable length.")
    result = decompose_goal(intent)
    assert not result.options and result.intent == intent
    assert "area" in goal_question(result)
    assert answer_goal(result, "scope", "Zone B").intent.stated.scope == "Zone B"


def test_no_fabricated_selection_in_contract():
    record = start().model_dump()
    with pytest.raises(ValidationError):
        GoalDecomposition.model_validate({**record, "primary_metric": "shaded_area",
                                          "selected_quote": "not in the request"})


def test_development_round_trip_and_contrast():
    results = {}
    for case_id, text in development_inputs():
        goal = decompose_goal(parse_intent(text))
        assert GoalDecomposition.model_validate_json(goal.model_dump_json()) == goal
        results[case_id] = goal
    for suffix in "ab":
        assert results["D49" + suffix].primary_metric is None
        assert results["D50" + suffix].primary_metric == "shaded_area"
        assert results["D57" + suffix].primary_metric is None
        assert results["D59" + suffix].primary_metric is None
