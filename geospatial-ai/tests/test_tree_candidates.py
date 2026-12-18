"""Hand-measured fixtures for B07.3. No local QTSC data required."""

from math import sqrt

import geopandas as gpd
import pytest
from pydantic import ValidationError
from shapely import MultiPolygon, Point, box

from geospatial_ai.spatial.tree_candidates import ScreeningRules, screen_candidates

RULES = ScreeningRules(version="test", source="Artificial strips", grid_step_m=1,
                       pit_radius_m=0.5, field_checks=("Check utilities.",))


def layer(features, crs=32648):
    return gpd.GeoSeries(features, crs=crs)


def screen(*, requested=2, **changes):
    inputs = dict(zones=layer({"A": box(0, 0, 14, 2)}),
                  sidewalks=layer({"A": box(0, -2, 14, 0)}),
                  existing=layer({"T": Point(0, 1)}),
                  rules=RULES, strip_width_m=2, existing_radius_m=3, proposed_radius_m=3)
    return screen_candidates(requested=requested, **{**inputs, **changes})


def test_hand_count_and_spacing_at_threshold():
    result = screen()
    assert len(result.candidates) == 45
    eligible = [c.candidate_id for c in result.candidates.values() if c.state == "eligible_demo"]
    assert eligible == [f"g1:{x}:1" for x in range(6, 14)]
    site = result.candidates["g1:6:1"]
    assert site.edge_m == site.sidewalk_distance_m == 1
    assert site.existing_distance_m == 6 and site.nearest_tree_id == "T"
    assert result.status == "sufficient_demo" and result.witness == ("g1:6:1", "g1:12:1")
    result.validate_layout(("g1:7:1", "g1:13:1"))


@pytest.mark.parametrize("ids", [
    (), ("g1:6:1",), ("g1:6:1", "g1:6:1"), ("g1:6:1", "g1:11:1"),
    ("g1:5:1", "g1:12:1"), ("g1:6:1", "unknown"), ("g1:6:1", "g1:12:0"),
])
def test_reject_invalid_full_layout(ids):
    with pytest.raises(ValueError):
        screen().validate_layout(ids)


def test_shortage_never_lowers_requested_count():
    result = screen(requested=50)
    assert result.status == "insufficient_candidates"
    assert result.requested == 50 and len(result.witness) == 2
    with pytest.raises(ValueError):
        result.validate_layout(result.witness)


def test_short_packing_is_inconclusive_even_when_a_different_pair_fits():
    # The western point conflicts with both eastern points, which are 8 m apart.
    zones = layer({"A": MultiPolygon([box(x-.5, y-.5, x+.5, y+.5)
                                      for x, y in [(1, 5), (3, 1), (3, 9)]])})
    result = screen(zones=zones, sidewalks=layer({"A": box(-1, 0, 0, 10)}),
                    strip_width_m=3, existing=layer({"T": Point(20, 1)}))
    assert result.status == "unconfirmed" and result.witness == ("g1:1:5",)
    result.validate_layout(("g1:3:1", "g1:3:9"))


def test_unverified_does_not_erase_known_violations():
    result = screen(sidewalks=layer({"B": box(0, -2, 14, 0)}))
    known = result.candidates["g1:0:0"]
    assert known.state == "rejected"
    assert known.reasons == ("insufficient_pit_clearance", "too_close_to_existing_tree",
                             "missing_sidewalk_segment")
    unknown = result.candidates["g1:6:1"]
    assert unknown.state == "unverified" and unknown.sidewalk_distance_m is None
    assert unknown.reasons == ("missing_sidewalk_segment",)
    assert not result.witness
    with pytest.raises(ValueError):
        result.validate_layout(("g1:6:1", "g1:12:1"))


def test_distant_segment_requires_review():
    result = screen(sidewalks=layer({"A": box(0, -2, 5, 0)}))
    site = result.candidates["g1:7:1"]
    assert site.sidewalk_distance_m == pytest.approx(sqrt(5))
    assert site.state == "unverified" and site.reasons == ("sidewalk_link_unverified",)


def test_seams_order_duplicate_points_and_tree_ties():
    zones = layer({"B": box(7, 0, 14, 2), "A": box(0, 0, 7, 2)})
    walks = layer({"B": box(7, -2, 14, 0), "A": box(0, -2, 7, 0)})
    trees = layer({"T2": Point(7, 10), "T1": Point(7, -8)})
    first = screen(zones=zones, sidewalks=walks, existing=trees)
    assert first == screen(zones=zones[::-1], sidewalks=walks[::-1], existing=trees[::-1])
    assert len(first.candidates) == 45
    seam = first.candidates["g1:7:1"]
    assert seam.edge_m == 1 and seam.segment_id == "A" and seam.nearest_tree_id == "T1"
    with pytest.raises(ValueError, match="too close"):
        first.validate_layout(("g1:7:1", "g1:8:1"))


def test_hole_and_partial_pit_clearance():
    zone = box(0, 0, 14, 4).difference(box(7.25, 0.75, 10, 3))
    result = screen(zones=layer({"A": zone}))
    assert "g1:8:1" not in result.candidates
    assert result.candidates["g1:7:1"].edge_m == pytest.approx(.25)
    assert result.candidates["g1:7:1"].state == "rejected"
    assert result.candidates["g1:10:2"].edge_m == 0


@pytest.mark.parametrize("strip", [box(0.1, .1, .9, .9), box(1, .9, 15, 1.1)])
def test_empty_grid_or_no_eligible_points(strip):
    result = screen(zones=layer({"A": strip}))
    assert result.status == "insufficient_candidates" and not result.witness


def test_dimensions_change_results_and_grid_ids():
    result = screen(rules=RULES.model_copy(update={"grid_step_m": 2}),
                    zones=layer({"A": box(0, 0, 14, 4)}), proposed_radius_m=2)
    assert result.new_spacing_m == 4 and result.existing_spacing_m == 5
    assert result.witness == ("g2:6:2", "g2:10:2")


@pytest.mark.parametrize("count", [True, 0, -1, 1.5])
def test_invalid_count(count):
    with pytest.raises(ValueError):
        screen(requested=count)


@pytest.mark.parametrize("updates", [{"grid_step_m": 0}, {"grid_step_m": True},
                                     {"pit_radius_m": float("nan")}, {"pit_radius_m": -1}])
def test_invalid_settings(updates):
    with pytest.raises(ValidationError):
        ScreeningRules.model_validate({**RULES.model_dump(), **updates})


def test_invalid_inputs_do_not_masquerade_as_zero_sites():
    for changes in [
        dict(zones=layer({"A": box(0, 0, 1, 1)}, 4326)),
        dict(existing=layer({})), dict(sidewalks=layer({})),
        dict(existing=layer({"T": Point(0, 1, 5)})),
        dict(existing=layer({"T": Point(0, 1)}, 4326)),
        dict(existing_radius_m=0), dict(strip_width_m=float("inf")),
    ]:
        with pytest.raises(ValueError):
            screen(**changes)
