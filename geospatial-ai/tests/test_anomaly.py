"""Independent rectangle, hole and disconnected component checks for B06.8."""

import geopandas as gpd
import pytest
from shapely import MultiPolygon, Point, Polygon, box, from_wkt

from geospatial_ai.spatial.anomaly import boundary_crossings

SITE = box(0, 0, 100, 100)


def layer(features, crs=32648):
    return gpd.GeoSeries(features, crs=crs)


@pytest.mark.parametrize("footprint,checked", [
    (box(10, 5, 20, 15), 1),   # Interior
    (box(0, 0, 15, 15), 1),    # Touch from inside
    (SITE, 1),                  # Coincident
    (box(-5, 10, 0, 20), 0),   # Edge contact
    (box(-2, -3, 0, 0), 0),    # Point contact
    (box(150, 5, 160, 20), 0), # Exterior
    (MultiPolygon([box(10, 5, 15, 10), box(-10, 5, -5, 10)]), 1),
])
def test_only_positive_area_on_both_sides_of_one_component_counts(footprint, checked):
    assert boundary_crossings(SITE, SITE, layer({"B": footprint})) == (checked, ())


def test_positive_area_rank_ties_and_exterior_evidence():
    buildings = layer({
        "D": box(-2, 10, 5, 15), "C": box(-4, 30, 6, 40), "A": box(95, 50, 104, 60),
    })
    checked, hits = boundary_crossings(SITE, SITE, buildings)
    assert checked == 3
    assert [(h.building_id, h.rank, h.outside.area) for h in hits] == [
        ("A", 1, 40), ("C", 1, 40), ("D", 3, 10),
    ]
    assert hits[0].crossing_parts_m2 == 90
    assert hits[0].outside.equals(box(100, 50, 104, 60))
    assert all(hit.outside.intersection(SITE).area == 0 for hit in hits)


def test_selection_filters_without_creating_or_truncating_crossings():
    buildings = layer({"cross": box(-5, 10, 15, 20), "inside": box(6, 10, 18, 20)})
    checked, hits = boundary_crossings(SITE, box(5, 12, 8, 14), buildings)
    assert checked == 2 and len(hits) == 1
    assert hits[0].outside.equals(box(-5, 10, 0, 20))
    assert hits[0].crossing_parts_m2 == 200
    assert boundary_crossings(SITE, box(15, 12, 18, 19), buildings) == (1, ())
    assert boundary_crossings(SITE, box(-10, 10, -2, 20), buildings) == (0, ())


def test_only_selected_crossing_parts_of_a_multipart_building():
    building = MultiPolygon([box(-2, 0, 2, 10), box(-3, 20, 3, 30), box(-10, 0, -5, 10)])
    buildings = layer({"one": building})
    count, (both,) = boundary_crossings(SITE, SITE, buildings)
    assert count == 1 and both.outside.area == 50 and both.crossing_parts_m2 == 100
    count, (first,) = boundary_crossings(SITE, box(0, 0, 10, 10), buildings)
    assert count == 1 and first.outside.area == 20 and first.crossing_parts_m2 == 40


@pytest.mark.parametrize("offset,selected", [
    (-0.001, True), (-1e-6, True), (-1e-9, False), (0, False), (0.001, False),
])
def test_selection_contact_ignores_projection_noise_only(offset, selected):
    # The building crosses the site, but the drawing only selects it from the right.
    building = box(20, 10, 40, 110)
    selection = box(40 + offset, 10, 50, 30)
    count, hits = boundary_crossings(SITE, selection, layer({"B": building}))
    assert count == len(hits) == int(selected)
    if selected:
        assert hits[0].outside.equals(box(20, 100, 40, 110))
        assert hits[0].crossing_parts_m2 == building.area


def test_projection_noise_does_not_select_a_second_wing():
    building = MultiPolygon([box(-2, 10, 5, 20), box(-3, 30, 4, 40)])
    selection = box(4 - 1e-9, 10, 10, 40)
    count, (hit,) = boundary_crossings(SITE, selection, layer({"B": building}))
    assert count == 1 and hit.crossing_parts_m2 == 70
    assert hit.outside.equals(box(-2, 10, 0, 20))


def test_holes_are_respected():
    site = SITE.difference(box(10, 10, 30, 30))
    buildings = layer({"cross": box(5, 12, 15, 15), "void": box(20, 20, 25, 25)})
    checked, (hit,) = boundary_crossings(site, site, buildings)
    assert checked == 1 and hit.outside.equals(box(10, 12, 15, 15))
    courtyard = box(-10, 10, 15, 20).difference(box(-8, 12, -2, 18))
    _, (hit,) = boundary_crossings(SITE, SITE, layer({"courtyard": courtyard}))
    assert hit.outside.area == 64 and hit.crossing_parts_m2 == 214


@pytest.mark.parametrize("buildings", [
    layer({"B": SITE}, crs=4326), layer({"": SITE}), layer({"B": Point(0, 0)}),
    layer({"B": Polygon()}), layer({"B": Polygon([(0, 0), (1, 1), (0, 1), (1, 0)])}),
    layer({"B": from_wkt("POLYGON M ((0 0 1, 0 5 1, 5 5 1, 0 0 1))")}),
    gpd.GeoSeries([SITE, SITE], index=["B", "B"], crs=32648),
])
def test_invalid_footprint_inputs_rejected(buildings):
    with pytest.raises(ValueError):
        boundary_crossings(SITE, SITE, buildings)
