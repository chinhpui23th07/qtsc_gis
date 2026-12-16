"""Discovery evidence, access, survey and boundary checks with synthetic geometry."""

import json
from uuid import uuid4

import geopandas as gpd
import pytest
from pydantic import ValidationError
from pyproj import Transformer
from shapely import LineString, Point, box, transform
from shapely.affinity import translate
from shapely.geometry import mapping, shape

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.insights.discovery_followup import explain_change, explain_ranking
from geospatial_ai.insights.opportunity import survey_plan
from geospatial_ai.orchestration import discovery as engine
from geospatial_ai.orchestration.opportunity import transfer_survey
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.schemas.insight import InsightList
from geospatial_ai.schemas.opportunity import SurveyContext

WHOLE = DiscoveryRequest(scope="whole_site")


def road(x0, x1, y):
    return LineString([(x0, y), (x1, y)])


def selection(x, y, width, height):
    to_web = Transformer.from_crs(32648, 4326, always_xy=True)
    poly = translate(box(x, y, x + width, y + height), 678000, 1200300)
    return DiscoveryRequest(scope="polygon", polygon=mapping(
        transform(poly, to_web.transform, interleaved=False),
    ))


@pytest.fixture
def scene(monkeypatch):
    config = adapter.load_config()
    roles = {r: (spec.dataset_id, spec.dataset_version) for r, spec in config.layers.items()}
    sources = {
        "boundary": {"site": box(-10, -10, 150, 120)},
        "parking": {"P": box(0, 0, 10, 10), "Q": box(20, 0, 30, 10)},
        "buildings": {"B": box(0, 0, 6, 10), "C": box(4, 0, 8, 10), "D": box(21, 0, 23, 10)},
        "roads": {"R1": road(0, 100, 20), "R2": road(0, 70, 50), "R3": road(0, 10, 90)},
        "trees": {"T": Point(5, 90)},
        "pedestrian_routes": {"demo": road(20, 50, 50)},
    }
    seen = []

    def read(cfg, catalog, role, root):
        match = catalog.query(cfg.requirement(role))
        if not match.candidates:
            raise LookupError("Private catalog")
        seen.append(role)
        if role not in sources:
            raise FileNotFoundError("Private location")
        return match.candidates[0], gpd.GeoSeries(
            {k: translate(g, 678000, 1200300) for k, g in sources[role].items()},
            crs=32648,
        )

    monkeypatch.setattr(engine, "read_layer", read)
    return roles, sources, seen


def run(scene, request=WHOLE, **options):
    return engine.discover_qtsc_insights(request, grants=set(scene[0].values()), **options)


def test_followup_explains_ties_and_corrects_non_leader_premise(scene):
    scene[1]["roads"]["R0"] = road(0, 100, 30)
    report = run(scene)
    first, _, third = report.groups[1].items
    assert "R0, R1 share first place at 100.00 m" in explain_ranking(report, first)
    answer = explain_ranking(report, third)
    assert "R2 ranks #3" in answer and "70.00 m" in answer
    assert "R0, R1 share first place" in answer


def test_followup_zero_is_measured_and_blocked_is_unknown(scene):
    scene[1]["roads"] = {"R": road(0, 10, 102)}
    original = run(scene)
    selected, = original.groups[1].items
    covered = run(scene, tree_radius_m=15)
    answer = explain_change(original, covered, "total_gap", selected)
    assert "no positive lengths" in answer and "unranked (0.00 m)" in answer
    del scene[1]["trees"]
    unavailable = run(scene, tree_radius_m=15)
    with pytest.raises(LookupError):
        explain_change(original, unavailable, "total_gap", selected)


def test_single_read_separate_objectives_and_units(scene):
    result = run(scene)
    assert sorted(scene[2]) == sorted(scene[0])
    conflict, gap, near = result.groups
    assert [group.kind for group in result.groups] == ["spatial_conflict", "spatial_gap", "cross_layer"]
    assert all(group.status == "evaluated" for group in result.groups)
    assert [[item.subject_id for item in group.items] for group in result.groups] == [
        ["P", "Q"], ["R1", "R2"], ["R2"],
    ]
    for group, key, value, unit in zip(result.groups, ["overlap_area", "total_gap", "corridor_gap"],
                                       [80, 100, 50], ["m²", "m", "m"]):
        top = group.items[0]
        assert group.criterion == top.criterion == key
        assert top.metrics[key].value == value and top.metrics[key].unit == unit
        assert top.rank == 1 and top.priority == "first_review"
        assert top.evidence.run_id == result.run_id
        assert top.next_action and top.limitation and top.confidence_basis
    assert conflict.items[0].metrics["overlap_share"].value == 80
    assert gap.items[0].metrics["longest_gap"].value == 100
    assert gap.items[1].priority == "subsequent_review" and gap.items[1].rank == 2
    assert gap.items[0].confidence == gap.items[1].confidence == "limited"
    assert near.items[0].confidence == "illustrative" and result.coverage.gap_in_corridors_m == 50
    assert InsightList.model_validate_json(result.model_dump_json()) == result


def test_evidence_links_to_the_correct_geometry_and_source_ids(scene):
    result = run(scene)
    hit, gap, near = (group.items[0] for group in result.groups)
    assert [s.feature_ids for s in hit.evidence.sources] == [("site",), ("P",), ("B", "C")]
    assert [s.feature_ids for s in gap.evidence.sources] == [("site",), ("R1",), ()]
    assert [s.feature_ids for s in near.evidence.sources] == [("site",), ("R2",), (), ("demo",)]
    assert shape(hit.evidence.geometries[0].model_dump()).equals(box(678000, 1200300, 678008, 1200310))
    assert shape(near.evidence.geometries[0].model_dump()).equals(road(678010, 678060, 1200350))
    for item in (hit, gap, near):
        assert item.evidence.crs == "EPSG:32648"
        for src in item.evidence.sources:
            assert (src.dataset_id, src.dataset_version) in scene[0].values()


def test_all_tied_leaders_have_same_priority_and_deterministic_order(scene):
    _, data, _ = scene
    data["parking"]["A"] = box(0, 0, 10, 10)
    data["roads"]["R0"] = road(0, 100, 20)
    data["roads"]["R4"] = road(0, 70, 50)
    result = run(scene)
    assert [[(item.subject_id, item.rank) for item in group.items] for group in result.groups] == [
        [("A", 1), ("P", 1), ("Q", 3)],
        [("R0", 1), ("R1", 1), ("R2", 3), ("R4", 3)],
        [("R2", 1), ("R4", 1)],
    ]
    for group in result.groups:
        assert group.items[0].priority == group.items[1].priority == "first_review"


def test_stable_subject_identity_and_run_specific_selection(scene):
    grants = set(scene[0].values())
    a = run(scene)
    b = run(scene, selection(-5, -5, 45, 100), corridor_radius_m=5)
    assert a.run_id != b.run_id and a.discovery.area != b.discovery.area
    old = a.groups[2].items[0]
    new = b.groups[2].items[0]
    assert old.insight_id == new.insight_id != a.groups[1].items[1].insight_id
    assert new.evidence.evidence_id != old.evidence.evidence_id
    assert old.metrics["corridor_gap"].value == 50
    assert new.metrics["corridor_gap"].value == pytest.approx(25)
    assert b.resolve(new.evidence.evidence_id, grants=grants) == new
    with pytest.raises(LookupError):
        b.resolve(old.evidence.evidence_id, grants=grants)


def test_revocation_rejects_stale_evidence_but_keeps_independent_layers(scene):
    result = run(scene)
    roles = scene[0]
    removed, version = roles.pop("pedestrian_routes")
    current = set(roles.values()) | {(removed, "wrong-version")}
    with pytest.raises(LookupError, match="unavailable"):
        result.resolve(result.groups[2].items[0].evidence.evidence_id, grants=current)
    gap = result.groups[1].items[0]
    assert result.resolve(gap.evidence.evidence_id, grants=current) == gap
    fresh = run(scene)
    assert fresh.groups[2].status == "blocked" and not fresh.groups[2].items
    assert fresh.coverage is None and fresh.groups[1].items
    assert version not in fresh.model_dump_json() and removed not in fresh.model_dump_json()


@pytest.mark.parametrize("role,blocked", [
    ("boundary", {0, 1, 2}), ("parking", {0}), ("buildings", {0}),
    ("roads", {1, 2}), ("trees", {1, 2}), ("pedestrian_routes", {2}),
])
def test_missing_and_denied_hide_names_and_block_only_dependencies(scene, role, blocked):
    roles, sources, seen = scene
    del sources[role]
    missing = run(scene)
    seen.clear()
    private = roles.pop(role)
    denied = run(scene)
    assert role not in seen
    assert [g.status for g in missing.groups] == [g.status for g in denied.groups]
    assert {i for i, g in enumerate(denied.groups) if g.status == "blocked"} == blocked
    for i, group in enumerate(denied.groups):
        assert bool(group.items) == (i not in blocked)
    for result in (missing, denied):
        for text in (*private, role, "Private location", "Private catalog"):
            assert text not in result.model_dump_json()


def test_no_targets_no_findings_and_outside_are_distinct(scene):
    no_targets = run(scene, selection(110, 100, 10, 10))
    assert all(g.status == "no_targets" and not g.items for g in no_targets.groups)
    outside = run(scene, selection(200, 200, 10, 10))
    assert outside.discovery.area is None
    assert all(g.status == "blocked" and not g.items for g in outside.groups)
    scene[1]["buildings"] = {"outside_lots": box(50, 60, 55, 65)}
    scene[1]["roads"] = {"covered": road(0, 10, 90)}
    clear = run(scene)
    assert all(g.status == "evaluated" and not g.items for g in clear.groups)
    assert clear.coverage.total_gap_m == 0 and clear.coverage.gap_in_corridors_percent is None


@pytest.mark.parametrize("damage", [
    "unit", "value", "run", "source", "subject", "duplicate", "order", "metric", "mixed",
    "percentage", "secondary_unit", "longest", "confidence", "stale_evidence", "version",
])
def test_reject_mismatched_evidence_and_rankings(scene, damage):
    payload = run(scene).model_dump(mode="json")
    group = payload["groups"][0]
    item = group["items"][0]
    if damage == "unit":
        item["metrics"]["overlap_area"]["unit"] = "m"
    elif damage == "value":
        item["metrics"]["overlap_area"]["value"] += 1
    elif damage == "run":
        item["evidence"]["run_id"] = str(uuid4())
    elif damage == "source":
        item["evidence"]["sources"].pop()
    elif damage == "subject":
        item["subject_id"] = "different"
    elif damage == "duplicate":
        group["items"][1]["insight_id"] = item["insight_id"]
    elif damage == "order":
        group["items"].reverse()
    elif damage == "metric":
        item["criterion"] = "total_gap"
    elif damage == "percentage":
        item["metrics"]["overlap_share"]["value"] = 99
    elif damage == "secondary_unit":
        item["metrics"]["parking_area_in_scope"]["unit"] = "m"
    elif damage == "longest":
        payload["groups"][1]["items"][0]["metrics"]["longest_gap"]["value"] = 1
    elif damage == "confidence":
        payload["groups"][2]["items"][0]["confidence"] = "limited"
    elif damage == "stale_evidence":
        item["evidence"]["evidence_id"] = str(uuid4())
    elif damage == "version":
        item["evidence"]["sources"][1]["dataset_version"] = "different"
    else:
        group["items"].append(payload["groups"][1]["items"][0])
    with pytest.raises(ValidationError):
        InsightList.model_validate(payload)


def test_boundary_crossing_insight_identity_and_revocation(scene):
    roles, data, seen = scene
    data["buildings"] = {"B": box(-20, 0, 20, 10), "other": box(80, 50, 100, 80)}
    grants = {roles["boundary"], roles["buildings"]}
    report, comparison = engine.discover_qtsc_scan(
        WHOLE, grants=grants, tree_radius_m=10, corridor_radius_m=10, include_boundary_checks=True,
    )
    assert comparison is None and seen == ["boundary", "buildings"]
    assert all(g.status == "blocked" for g in report.groups[:-1])
    crossing, = report.groups[-1].items
    assert [s.feature_ids for s in crossing.evidence.sources] == [("site",), ("B",)]
    assert crossing.metrics["outside_area"].value == 100
    assert crossing.metrics["outside_share"].value == 25
    assert report.resolve(crossing.evidence.evidence_id, grants=grants) == crossing
    with pytest.raises(LookupError):
        report.resolve(crossing.evidence.evidence_id, grants={roles["boundary"]})
    assert InsightList.model_validate_json(report.model_dump_json()) == report
    for key in ("outside_share", "outside_area"):
        payload = report.model_dump()
        payload["groups"][-1]["items"][0]["metrics"][key]["value"] += 1
        with pytest.raises(ValidationError):
            InsightList.model_validate(payload)


def test_boundary_crossing_inside_footprint_is_evaluated_without_findings(scene):
    report, _ = engine.discover_qtsc_scan(
        selection(1, 1, 3, 3), grants=set(scene[0].values()),
        tree_radius_m=10, corridor_radius_m=10, include_boundary_checks=True,
    )
    group = report.groups[-1]
    assert group.kind == "spatial_anomaly" and group.status == "evaluated" and not group.items


def test_survey_leaders_keep_ties_and_use_exact_corridor_parts(scene):
    scene[1]["roads"]["R0"] = road(0, 100, 30)
    report = run(scene)
    total = survey_plan(report, "total_gap")
    near = survey_plan(report, "corridor_gap")
    grants = set(scene[0].values())
    assert [report.resolve(key, grants=grants).subject_id for key in total.evidence_ids] == ["R0", "R1"]
    key, = near.evidence_ids
    selected = report.resolve(key, grants=grants)
    assert selected.subject_id == "R2" and selected.metrics["corridor_gap"].value == 50
    assert shape(selected.evidence.geometries[0].model_dump()).equals(road(678010, 678060, 1200350))
    assert "pedestrians" in near.field_checks[-1] and near.field_checks[:-1] == total.field_checks
    assert not set(total.evidence_ids).intersection(near.evidence_ids)
    assert len(scene[2]) == 6


def test_survey_no_fallback_on_missing_or_empty_evidence(scene):
    grants = set(scene[0].values())
    report = engine.discover_qtsc_insights(WHOLE, grants=grants - {scene[0]["pedestrian_routes"]})
    assert survey_plan(report, "corridor_gap") is None
    assert survey_plan(report, "total_gap")
    report = engine.discover_qtsc_insights(WHOLE, grants=grants - {scene[0]["trees"]})
    assert survey_plan(report, "total_gap") is None
    assert survey_plan(report, "corridor_gap") is None
    for region in (selection(110, 100, 10, 10), selection(200, 200, 10, 10)):
        assert survey_plan(run(scene, region), "total_gap") is None
    scene[1]["roads"] = {"covered": road(0, 10, 90)}
    assert survey_plan(run(scene), "total_gap") is None


class DraftReceiver:
    def __init__(self, verified):
        self.verified = verified
        self.opened = []

    def verified_inputs(self, context):
        return self.verified

    def open_draft(self, context):
        self.opened.append(context)


@pytest.mark.parametrize("destination,required", [
    ("evaluate_proposal", {"planting_constraints", "proposed_location"}),
    ("spatial_optimization", {"planting_constraints", "candidate_sites", "budget"}),
])
@pytest.mark.parametrize("objective", ["total_gap", "corridor_gap"])
def test_survey_transfer_checks_each_input_and_preserves_scope(scene, objective, destination, required):
    report = run(scene, selection(-30, 0, 100, 80), tree_radius_m=15, corridor_radius_m=5)
    assert report.discovery.area.clipped
    plan = survey_plan(report, objective)
    assert set(plan.required_inputs[destination]) == required
    key = plan.evidence_ids[0]
    grants = set(scene[0].values())
    target = DraftReceiver(set())

    def transfer():
        transfer_survey(report, key, objective=objective, destination=destination, grants=grants,
                        tools={(destination, objective): target})

    for missing in required:
        target.verified = required - {missing}
        with pytest.raises(ValueError, match=missing):
            transfer()
        assert not target.opened
    target.verified = required
    transfer()
    context, = target.opened
    assert context.area == report.discovery.area
    assert context.project == report.discovery.project and context.snapshot == report.discovery.snapshot
    assert context.objective == objective and context.settings == report.settings
    assert context.finding == report.resolve(key, grants=grants)
    assert context.finding.evidence.run_id == report.run_id
    assert SurveyContext.model_validate_json(context.model_dump_json()) == context
    wrong = "total_gap" if objective == "corridor_gap" else "corridor_gap"
    with pytest.raises(ValidationError, match="selected objective"):
        SurveyContext.model_validate({**context.model_dump(), "objective": wrong})


def test_survey_transfer_rejects_unrelated_or_stale_selection(scene):
    report = run(scene)
    top, other = report.groups[1].items
    receiver = DraftReceiver({"planting_constraints", "proposed_location"})
    tools = {("evaluate_proposal", "total_gap"): receiver}
    grants = set(scene[0].values())

    def transfer(item, registry, access):
        transfer_survey(report, item.evidence.evidence_id, objective="total_gap",
                        destination="evaluate_proposal", grants=access, tools=registry)

    for item in (report.groups[0].items[0], report.groups[2].items[0], other):
        with pytest.raises(ValueError, match="survey priority"):
            transfer(item, tools, grants)
    with pytest.raises(LookupError, match="Evidence"):
        transfer(run(scene).groups[1].items[0], tools, grants)
    with pytest.raises(LookupError, match="Evidence"):
        transfer(top, tools, grants - {scene[0]["trees"]})
    for registry in ({}, {("evaluate_proposal", "corridor_gap"): receiver},
                     {("spatial_optimization", "total_gap"): receiver}):
        with pytest.raises(LookupError, match="compatible"):
            transfer(top, registry, grants)
    assert not receiver.opened


def test_current_application_permissions_do_not_expand():
    grants = set(json.loads((adapter.ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    result = engine.discover_qtsc_insights(WHOLE, grants=grants)
    assert all(group.status == "blocked" and not group.items for group in result.groups)
    assert result.discovery.area is not None and result.coverage is None
