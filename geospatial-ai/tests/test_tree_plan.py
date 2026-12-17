"""B07.1 plan-only interaction tests with local metadata and no GIS calls."""

import json
from pathlib import Path
from shutil import copyfile
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from geospatial_ai.api.app import ROOT, create_app
from geospatial_ai.orchestration.tree_plan import InvalidTreeAnswer, plan_trees
from geospatial_ai.schemas.dataset import CatalogSchema
from geospatial_ai.schemas.tree_plan import TreePlan, TreeRequest
from geospatial_ai.semantic.catalog import LocalCatalog

ORIGINAL = "I want to plant 50 trees at QTSC to improve the walking experience."
FIND = ("task", "Find new locations")
AREA = ("metric", "Shaded sidewalk area")
PEOPLE = ("metric", "Shaded person-minutes")
INSTANT = ("time_window", "noon on June 1, 2030")
INTERVAL = ("time_window", "11:00 to 14:00 on 2030-06-01")
FIXTURE = CatalogSchema.model_validate_json((Path(__file__).parent / "fixtures/catalog_en.json").read_bytes())
VISIBLE = {(d.dataset_id, d.dataset_version) for d in FIXTURE.datasets}


def payload(*turns, question=ORIGINAL):
    return {"request_id": "tree-plan-1", "question": question,
            "answers": [{"field": key, "answer": value} for key, value in turns]}


def plan(*turns, question=ORIGINAL, catalog=None):
    request = TreeRequest.model_validate(payload(*turns, question=question))
    return plan_trees(request, project="QTSC", crs="EPSG:32648", timezone=ZoneInfo("Asia/Ho_Chi_Minh"),
                      get_catalog=catalog or (lambda: LocalCatalog(FIXTURE, grants=VISIBLE)))


def no_catalog():
    pytest.fail("Metadata was accessed before the request was confirmed.")


def test_original_request_requires_three_decisions_and_preserves_inputs():
    for turns, expected in [((), "task"), ((FIND,), "metric"), ((FIND, AREA), "time_window")]:
        response = plan(*turns, catalog=no_catalog)
        assert response.mode == "plan_only" and response.status == "needs_input"
        assert not response.shade_inputs and response.field == expected
        assert response.goal.intent.stated.scope == "QTSC"
        assert response.goal.intent.stated.quantity.value == 50
        assert response.goal.intent.stated.goal == "improve the walking experience"
        assert response.goal.intent.stated.time_window is None
        if expected != "time_window":
            assert response.goal.primary_metric is None
        assert TreePlan.model_validate_json(response.model_dump_json()) == response


@pytest.mark.parametrize("metric,period,unit,start,end", [
    (AREA, INSTANT, "m²", 12, None),
    (PEOPLE, INTERVAL, "person-minutes", 11, 14),
])
def test_project_time_and_required_roles(metric, period, unit, start, end):
    result = plan(FIND, metric, period)
    assert result.status == "metadata_matched" and result.mode == "plan_only"
    assert result.goal.selected.unit == unit and result.field is None
    assert result.timezone == "Asia/Ho_Chi_Minh"
    roles = {entry.requirement.role for entry in result.shade_inputs}
    common = {"sidewalks", "existing_canopy", "proposed_canopy", "buildings", "solar_position"}
    assert roles == common | ({"pedestrian_occupancy"} if end else set())
    for row in result.shade_inputs:
        assert row.data_status == "simulated" and row.dataset_version == "1"
        assert row.requirement.area == "QTSC"
        assert row.requirement.when.start.isoformat() == f"2030-06-01T{start}:00:00+07:00"
        if end:
            assert row.requirement.when.end.isoformat() == f"2030-06-01T{end}:00:00+07:00"
        else:
            assert row.requirement.when.end is None
    assert TreePlan.model_validate_json(result.model_dump_json()) == result


def test_missing_occupancy_only_blocks_person_minutes():
    grants = VISIBLE - {("example_pedestrian_occupancy", "1")}
    def reduced():
        return LocalCatalog(FIXTURE, grants=grants)
    area = plan(FIND, AREA, INSTANT, catalog=reduced)
    people = plan(FIND, PEOPLE, INTERVAL, catalog=reduced)
    assert area.status == "metadata_matched" and people.status == "data_gap"
    assert people.goal.primary_metric == "shaded_person_minutes"
    assert [e.requirement.role for e in people.shade_inputs if e.status != "matched"] == ["pedestrian_occupancy"]
    assert "example_pedestrian_occupancy" not in people.model_dump_json()
    assert "Walking routes" in people.message


def test_ambiguous_versions_are_never_selected_by_order():
    source = next(d for d in FIXTURE.datasets if d.role == "sidewalks")
    duplicate = source.model_copy(update={"dataset_version": "2"})
    catalog = CatalogSchema(schema_version="1.0", datasets=(*FIXTURE.datasets, duplicate))
    result = plan(FIND, AREA, INSTANT,
                  catalog=lambda: LocalCatalog(catalog, grants=VISIBLE | {(source.dataset_id, "2")}))
    assert result.status == "data_gap"
    row, = [row for row in result.shade_inputs if row.status == "ambiguous"]
    assert row.requirement.role == "sidewalks" and row.dataset_version is None
    assert source.dataset_id not in result.model_dump_json()


@pytest.mark.parametrize("count", [1, 12, 30, 50, 100])
def test_new_count_and_explicit_metric_need_no_default_answers(count):
    question = (f"Find locations for {count} trees at qtsc to maximize shaded sidewalk area "
                "at noon on June 1, 2030.")
    result = plan(question=question)
    assert result.status == "metadata_matched"
    assert result.goal.intent.stated.quantity.value == count
    assert result.goal.intent.stated.scope == "qtsc"
    assert all(s.requirement.area == "QTSC" for s in result.shade_inputs)


def test_missing_scope_and_count_can_be_resolved_one_at_a_time():
    question = "I want to plant trees to improve walking comfort."
    assert plan(FIND, question=question, catalog=no_catalog).field == "scope"
    turns = [FIND, ("scope", "QTSC")]
    assert plan(*turns, question=question, catalog=no_catalog).field == "quantity"
    result = plan(*turns, ("quantity", "thirty trees"), AREA, INSTANT, question=question)
    assert result.goal.intent.stated.quantity.value == 30
    assert result.goal.intent.stated.quantity.quote == "thirty"
    assert result.status == "metadata_matched"


@pytest.mark.parametrize("count", ["", "0", "-5", "2.5", "30 or 50", "30 trees or 50"])
def test_missing_invalid_or_ambiguous_count_is_not_a_budget(count):
    question = f"Where should I plant {count} trees at QTSC to improve walking comfort?"
    assert plan(question=question, catalog=no_catalog).field == "quantity"


@pytest.mark.parametrize("span", ["between 5 and 10", "5–10", "5-10", "5 to 10", "between five and ten"])
def test_range_requires_an_explicit_count_before_planning(span):
    question = ORIGINAL.replace("50", span)
    pending = plan(FIND, question=question, catalog=no_catalog)
    assert pending.field == "quantity" and pending.goal.intent.stated.quantity is None
    with pytest.raises(InvalidTreeAnswer):
        plan(FIND, AREA, INSTANT, question=question, catalog=no_catalog)
    result = plan(FIND, ("quantity", "7"), AREA, INSTANT, question=question)
    assert result.status == "metadata_matched" and result.goal.intent.stated.quantity.value == 7


def test_ceiling_is_not_an_exact_count_and_still_limits_the_answer():
    question = "Where should I plant at most 50 trees at QTSC to improve walking comfort?"
    assert plan(question=question, catalog=no_catalog).field == "quantity"
    with pytest.raises(InvalidTreeAnswer):
        plan(("quantity", "51"), question=question, catalog=no_catalog)
    result = plan(("quantity", "40"), AREA, INSTANT, question=question)
    assert result.goal.intent.stated.quantity.value == 40
    assert "at most 50" in result.goal.intent.stated.constraints


def test_competing_measures_require_one_priority():
    question = "Where should I plant 50 trees at QTSC to balance shaded sidewalk area and shaded person-minutes?"
    result = plan(question=question, catalog=no_catalog)
    assert result.field == "priorities" and result.goal.selected is None
    chosen = plan(("priorities", "Shaded person-minutes"), INTERVAL, question=question)
    assert chosen.goal.primary_metric == "shaded_person_minutes"


@pytest.mark.parametrize("time", ["noon on 2030-06-01 UTC", "noon or 14:00 on 2030-06-01",
                                 "noon on 2030-06-01 and 15:00"])
def test_never_assume_a_foreign_or_ambiguous_clock_is_local(time):
    question = f"Where should I plant 50 trees at QTSC to maximize shaded sidewalk area at {time}?"
    result = plan(question=question, catalog=no_catalog)
    turns = [AREA] if result.field == "metric" else []
    assert plan(*turns, question=question, catalog=no_catalog).field == "time_window"
    corrected = plan(*turns, ("time_window", "13:00 on 2030-06-01"), question=question)
    assert corrected.shade_inputs[0].requirement.when.start.hour == 13


def test_do_not_pick_one_of_two_named_sites():
    question = "Where should I plant 50 trees at QTSC and ABC to improve walking comfort?"
    assert plan(question=question, catalog=no_catalog).field == "scope"


def test_no_metric_in_a_bare_tree_request():
    result = plan(question="Where should I plant 50 trees at QTSC?", catalog=no_catalog)
    assert result.field == "metric" and result.goal.primary_metric is None
    assert len(result.goal.options) == 2


@pytest.mark.parametrize("turns", [
    [AREA], [FIND, FIND], [FIND, ("metric", "Both")], [FIND, ("metric", "Not shaded sidewalk area")],
    [FIND, AREA, INTERVAL], [FIND, PEOPLE, INSTANT],
    [FIND, AREA, ("time_window", "noon on 2030-02-30")],
    [FIND, AREA, ("time_window", "not noon on 2030-06-01")],
    [FIND, PEOPLE, ("time_window", "14:00 to 11:00 on 2030-06-01")],
    [FIND, AREA, INSTANT, ("quantity", "1")],
])
def test_out_of_order_and_ambiguous_answers_are_rejected(turns):
    with pytest.raises(InvalidTreeAnswer):
        plan(*turns, catalog=no_catalog)


@pytest.mark.parametrize("question", [
    "Where should I plant 50 trees at ABC to improve walking comfort?",
    "Where should I put 50 charging stations at QTSC?",
    "Where should I plant 50 trees at QTSC to minimize shaded sidewalk area?",
    "Where should I plant 50 trees at QTSC to reduce construction costs?",
    "Do not plant 50 trees at QTSC to maximize shaded sidewalk area.",
])
def test_reject_wrong_site_entity_or_goal_without_data_lookup(question):
    assert plan(question=question, catalog=no_catalog).status == "unsupported"


def test_proposal_is_not_automatically_converted_to_new_locations():
    answer = plan(("task", "Evaluate a proposal"), catalog=no_catalog)
    assert answer.status == "unsupported" and answer.goal.intent.task == "evaluate_proposal"


def test_unavailable_data_cannot_be_labeled_as_matched():
    result = plan(FIND, AREA, INSTANT, catalog=lambda: LocalCatalog(FIXTURE, grants=set()))
    assert result.status == "data_gap"
    assert all(row.dataset_id is None for row in result.shade_inputs)
    with pytest.raises(ValidationError):
        TreePlan.model_validate({**result.model_dump(), "status": "metadata_matched"})


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_api_checks_only_metadata_and_rejects_client_overrides(tmp_path, monkeypatch):
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("qtsc_demo.json", "qtsc_discovery.json"):
        copyfile(ROOT / "configs" / name, configs / name)
    transport = httpx.ASGITransport(app=create_app(tmp_path))
    monkeypatch.setattr("geospatial_ai.adapters.qtsc_discovery.read_layer",
                        lambda *args: pytest.fail("Unexpected GIS read"))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        route = "/trees/plan"
        first = await client.post(route, json=payload())
        assert first.status_code == 200 and first.json()["field"] == "task"
        complete = payload(FIND, AREA, INSTANT)
        missing = await client.post(route, json=complete)
        assert missing.status_code == 503 and str(tmp_path) not in missing.text
        path = configs / "qtsc_discovery_grants.local.json"
        path.write_text(json.dumps({}))
        denied = await client.post(route, json=complete)
        assert denied.status_code == 200 and denied.json()["status"] == "data_gap"
        assert "gpkg" not in denied.text and "coordinates" not in denied.text
        assert (await client.post(route, json=payload(PEOPLE))).status_code == 422
        for extra in ({"grants": {}}, {"timezone": "UTC"}, {"mode": "execute"},
                      {"quantity": 30}, {"primary_metric": "shaded_area"}):
            assert (await client.post(route, json={**complete, **extra})).status_code == 422
