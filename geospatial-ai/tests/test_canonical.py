"""Contract tests use small synthetic geometries, independent of the QTSC files."""

import pytest
from pydantic import ValidationError

from geospatial_ai.schemas.canonical import Attribute, CanonicalDataSchema, DataStatus

RING = [[0, 0], [4, 0], [4, 4], [0, 0]]
POINT = {"type": "Point", "coordinates": [677700, 1200000]}


def record(**overrides):
    return {
        "feature_id": "project-1",
        "entity_type": "TestFeature",
        "provenance": {
            "source": "test",
            "dataset_id": "sample",
            "dataset_version": "2026-12-14",
            "layer": "features",
            "source_feature_id": "01",
        },
        "geometry": POINT,
        "crs": "EPSG:32648",
        **overrides,
    }


@pytest.mark.parametrize("geometry", [
    POINT,
    {"type": "LineString", "coordinates": [[0, 0], [3, 4]]},
    {"type": "Polygon", "coordinates": [RING]},
    {"type": "MultiPolygon", "coordinates": [[RING]]},
])
def test_round_trip(geometry):
    feature = CanonicalDataSchema(**record(geometry=geometry))
    assert feature.geometry.model_dump(mode="json") == geometry
    assert feature.status == DataStatus.UNKNOWN
    assert feature.provenance.source_feature_id == "01"
    assert CanonicalDataSchema.model_validate_json(feature.model_dump_json()) == feature


def test_missing_unit_keeps_raw_value_unknown():
    feature = CanonicalDataSchema(**record(attributes={
        "height": {"kind": "measurement", "value": 7, "source_field": "h"},
        "species": {"kind": "code", "value": "003"},
    }))
    height = feature.attributes["height"]
    assert height.unit is None
    assert height.status == DataStatus.UNKNOWN
    assert height.value == 7
    assert feature.attributes["species"].value == "003"


def test_attribute_origin_can_differ_from_geometry():
    feature = CanonicalDataSchema(**record(status="measured", attributes={
        "height": {"kind": "measurement", "value": 10.5, "unit": "m", "status": "estimated"},
        "traffic": {"kind": "count", "value": 12, "status": "simulated"},
    }))
    assert feature.status == DataStatus.MEASURED
    assert feature.attributes["height"].status == DataStatus.ESTIMATED
    assert feature.attributes["traffic"].status == DataStatus.SIMULATED


@pytest.mark.parametrize("values", [
    {"kind": "measurement", "value": 4, "status": "measured"},
    {"kind": "measurement", "value": 4, "status": "estimated", "unit": "  "},
    {"kind": "measurement", "value": None, "status": "measured", "unit": "m"},
    {"kind": "measurement", "value": True},
    {"kind": "measurement", "value": float("nan")},
    {"kind": "count", "value": -1},
    {"kind": "code", "value": 2, "unit": "m"},
])
def test_bad_attributes(values):
    with pytest.raises(ValidationError):
        Attribute(**values)


@pytest.mark.parametrize("changes", [
    {"feature_id": " "},
    {"schema_version": "2.0"},
    {"provenance": {}},
    {"crs": "EPSG:99999999"},
    {"crs": "EPSG:4326"},
    {"vertical_datum": "unknown"},
    {"geometry": {"type": "Point", "coordinates": [1, 2, 3]}},
    {"geometry": {"type": "Point", "coordinates": [float("inf"), 0]}},
    {"geometry": {"type": "LineString", "coordinates": [[0, 0], [0, 0]]}},
    {"geometry": {"type": "LineString", "coordinates": [[1, 2], [2, 3, 4]]}},
    {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [4, 0], [4, 4], [0, 4]]]}},
    {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [4, 4], [0, 4], [4, 0], [0, 0]]]}},
    {"geometry": {"type": "MultiPolygon", "coordinates": []}},
])
def test_invalid_record(changes):
    with pytest.raises(ValidationError):
        CanonicalDataSchema(**record(**changes))


@pytest.mark.parametrize("datum", ["unknown", "EGM2008"])
def test_z_reference_must_be_explicit(datum):
    feature = CanonicalDataSchema(**record(
        crs="EPSG:4326",
        geometry={"type": "Point", "coordinates": [106.63, 10.85, 4]},
        vertical_datum=datum,
    ))
    assert feature.vertical_datum == datum
