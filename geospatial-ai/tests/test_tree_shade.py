"""Analytical B07.4 shadow projections and overlap checks in projected metres."""

from math import hypot, pi, sqrt

import geopandas as gpd
import pytest
from pyproj import Transformer
from shapely import MultiPolygon, Point, Polygon, box

from geospatial_ai.spatial.tree_shade import Sun, building_shadow, grid_convergence, prepare_shade


@pytest.mark.parametrize("azimuth,expected", [
    (0, (0, -4)), (90, (-4, 0)), (180, (0, 4)), (270, (4, 0)),
    (45, (-sqrt(8), -sqrt(8))),
])
def test_offsets_point_away_from_sun(azimuth, expected):
    assert Sun(azimuth, 45).offset(4) == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("azimuth,elevation", [
    (360, 30), (-1, 20), (float("nan"), 20), (0, 0), (15, -2), (50, 91), (0, float("nan")),
])
def test_reject_invalid_solar_input(azimuth, elevation):
    with pytest.raises(ValueError):
        Sun(azimuth, elevation)


@pytest.mark.parametrize("height", [0, -1, float("inf"), float("nan")])
def test_reject_invalid_height(height):
    with pytest.raises(ValueError):
        building_shadow(box(0, 0, 2, 3), height, Sun(0, 45))


def test_true_north_agrees_with_projected_meridian():
    transform = Transformer.from_crs(4326, 32648, always_xy=True)
    origin = Point(*transform.transform(106.63, 10.85))
    north = Point(*transform.transform(106.63, 10.85001))
    dx, dy = origin.x - north.x, origin.y - north.y
    offset = Sun(0, 45, grid_convergence(origin)).offset(1)
    assert offset == pytest.approx((dx / hypot(dx, dy), dy / hypot(dx, dy)), abs=1e-8)


def test_prism_sweeps_walls_even_when_roof_shadow_is_disjoint():
    roof = box(0, 0, 2, 3)
    shadow = building_shadow(roof, 5, Sun(90, 45))
    assert shadow.is_valid
    assert shadow.symmetric_difference(box(-5, 0, 2, 3)).area < 1e-10
    assert shadow.area == pytest.approx(21)
    assert building_shadow(roof, 5, Sun(10, 90)).equals(roof)


def test_courtyard_is_partially_shaded_and_disjoint_parts_stay_separate():
    courtyard = box(0, 0, 10, 10).difference(box(2, 2, 8, 8))
    footprint = MultiPolygon([courtyard, box(20, 0, 22, 1)])
    shadow = building_shadow(footprint, 2, Sun(0, 45))
    assert shadow.is_valid
    # Outer rectangle 10 x 12, unshaded courtyard 6 x 4, second block 2 x 3.
    assert shadow.area == pytest.approx(102)
    assert shadow.contains(Point(5, 7)) and not shadow.contains(Point(5, 4))
    assert not shadow.contains(Point(15, 0))


def test_concave_recess_is_not_filled_by_a_global_hull():
    footprint = Polygon([(0, 0), (6, 0), (6, 2), (2, 2), (2, 6), (0, 6)])
    shadow = building_shadow(footprint, 1, Sun(270, 45))
    assert shadow.area == pytest.approx(26)
    assert not shadow.contains(Point(4, 3))


def frame(key, surface, height=1, crs=32648):
    return gpd.GeoDataFrame({"height": [height]}, geometry=[surface], index=[key], crs=crs)


def scene(sun=Sun(0, 90)):
    walks = gpd.GeoSeries({"L": box(0, 0, 7, 2), "R": box(5, 0, 10, 2)}, crs=32648)
    building = frame("block", box(0, 2, 3, 3), height=2)
    existing = frame("tree", box(2, 0, 5, 2))
    return prepare_shade(walks, building, existing, sun)


def test_union_before_measuring_on_sidewalks():
    baseline = scene(Sun(0, 45))
    assert baseline.sidewalks.area == 20
    # Building covers x=[0,3], y=[0,2]. Tree covers x=[2,5], y=[0,1].
    assert baseline.before.area == pytest.approx(6 + 3 - 1)
    proposed = {"A": box(4, -3, 8, 2), "B": box(6, 0, 12, 3)}
    change = baseline.measure(proposed)
    assert change.proposed.area == pytest.approx(12)
    assert change.added.area == pytest.approx(11)
    assert change.after.area == pytest.approx(19)
    assert change.added.intersection(change.before).area == pytest.approx(0)
    assert change.added.difference(baseline.sidewalks).area == pytest.approx(0)
    assert change.after.equals(change.before.union(change.added))
    assert baseline.measure(dict(reversed(proposed.items()))).added.equals(change.added)


def test_duplicate_new_shadows_and_mixed_contacts():
    baseline = scene()
    shadow = MultiPolygon([box(6, 0, 8, 2), box(9, 2, 10, 3)])
    change = baseline.measure({"A": shadow, "B": shadow})
    assert change.before.area == 6 and change.added.area == 4
    assert change.added.equals(box(6, 0, 8, 2))


@pytest.mark.parametrize("proposal", [
    {}, {"outside": box(20, 0, 21, 1)}, {"touch": box(10, 0, 12, 1)},
    {"covered": box(2, 0, 5, 2)},
])
def test_zero_gain_is_valid(proposal):
    result = scene().measure(proposal)
    assert result.added.is_empty and result.after.equals(result.before)


def test_canopy_is_translated_without_a_wall_and_low_sun_casts_longer_shadow():
    disk = Point(5, 5).buffer(1, quad_segs=32)
    canopy = frame("tree", disk, height=5)
    walks = gpd.GeoSeries({"R": box(0, -2, 10, 2)}, crs=32648)
    building = frame("block", box(50, 50, 51, 51))
    low = prepare_shade(walks, building, canopy, Sun(0, 45))
    high = prepare_shade(walks, building, canopy, Sun(0, 90))
    assert low.before.area == pytest.approx(pi, rel=0.0005)
    assert low.existing["tree"].area == pytest.approx(disk.area)
    assert low.existing["tree"].centroid.distance(Point(5, 0)) < 1e-10
    assert high.before.is_empty


def test_missing_layer_or_invalid_surface_is_not_zero_benefit():
    block = frame("B", box(0, 0, 1, 2))
    for bad in (block.geometry.iloc[:0], block.geometry.to_crs(4326)):
        with pytest.raises(ValueError):
            prepare_shade(bad, block, block, Sun(90, 35))
    with pytest.raises(ValueError):
        scene().measure({"invalid": Polygon()})
