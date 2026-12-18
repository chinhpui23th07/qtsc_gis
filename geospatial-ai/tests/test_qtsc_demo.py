"""B01 local integration checks against the pinned QTSC project sources."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

import pytest
from shapely.geometry import Point, shape

from experiments.prepare_qtsc_demo import CONFIG, ROOT, SOURCE, build, read_source
from geospatial_ai.adapters.qtsc_demo import ROLES, file_version, read_demo_layer
from geospatial_ai.agents.datasets import requirements_for_goal
from geospatial_ai.agents.goals import answer_goal, decompose_goal
from geospatial_ai.agents.intent import parse_intent
from geospatial_ai.schemas.dataset import CatalogSchema, TimeWindow
from geospatial_ai.semantic.catalog import LocalCatalog

SETTINGS = json.loads(CONFIG.read_text())
SNAPSHOT = datetime.fromisoformat(SETTINGS["snapshot"])


@pytest.fixture(scope="module")
def folder():
    if not SOURCE.exists():
        pytest.skip("The private T02 source folder is absent.")
    with TemporaryDirectory(dir=ROOT) as temporary:
        output = Path(temporary) / "snapshot"
        build(output)
        yield output


@pytest.fixture(scope="module")
def catalog(folder):
    path = folder / "catalog.json"
    schema = CatalogSchema.model_validate_json(path.read_bytes())
    grants = {(d.dataset_id, d.dataset_version) for d in schema.datasets}
    return LocalCatalog.from_json(path, grants=grants)


@pytest.fixture(scope="module")
def needs():
    state = decompose_goal(parse_intent("Can I install a utility pole here?"))
    state = answer_goal(answer_goal(state, "task", "Evaluate a proposal"), "scope", "QTSC")
    requests = requirements_for_goal(
        state, crs="EPSG:32648", timezone=ZoneInfo("Asia/Ho_Chi_Minh"), as_of=SNAPSHOT, demo=True,
    )
    return {r.role: r for r in requests}


@pytest.fixture(scope="module")
def features(folder, catalog, needs):
    return {role: read_demo_layer(folder, catalog.query(needs[role])) for role in ROLES}


def test_sqlite_metadata_and_catalog_agree(folder, features):
    ids = []
    for role, records in features.items():
        path = folder / f"{role}.gpkg"
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            kind = "LINESTRING" if role == "underground_utilities" else "POLYGON"
            assert db.execute("SELECT table_name, geometry_type_name, srs_id, z FROM gpkg_geometry_columns").fetchall() == [
                (role, kind, 32648, 0)
            ]
            assert db.execute(f'SELECT COUNT(*) FROM "{role}"').fetchone()[0] == len(records)
        version = file_version(path)
        for item in records:
            ids.append(item.feature_id)
            assert item.provenance.dataset_version == version and item.crs == "EPSG:32648"
            assert item.provenance.source_feature_id and item.vertical_datum is None
            assert item.status == ("simulated" if role == "underground_utilities" else "estimated")
    assert len(set(ids)) == len(ids)


def test_inside_outside_and_partial_buildings(features):
    boundary, = features["boundary"]
    site = shape(boundary.geometry.model_dump())
    assert SETTINGS["sources"]["boundary"] in boundary.feature_id
    assert site.contains(Point(678000, 1200300))
    # This point is inside the bounding box but outside the polygon.
    point = Point(677475, 1200695)
    assert site.envelope.contains(point) and not site.covers(point)
    buildings = features["buildings"]
    assert len(buildings) == 209
    crossing = set()
    for item in buildings:
        footprint = shape(item.geometry.model_dump())
        assert footprint.intersects(site)
        if not site.covers(footprint):
            crossing.add(item.provenance.source_feature_id)
    assert crossing == {"B102", "B103", "B150"}


def test_sample_lines_have_source_segments_and_unique_assets(features):
    with closing(sqlite3.connect(f"{(SOURCE / 'roads.gpkg').as_uri()}?mode=ro", uri=True)) as db:
        road_ids = {r[0] for r in db.execute("SELECT seg_id FROM roads")}
    site = shape(features["boundary"][0].geometry.model_dump())
    lines = features["underground_utilities"]
    assert lines and len({r.attributes["asset_id"].value for r in lines}) == len(lines)
    for item in lines:
        assert item.provenance.source_feature_id in road_ids
        assert SETTINGS["sources"]["roads"] in item.provenance.source
        line = shape(item.geometry.model_dump())
        assert line.is_simple and site.covers(line)
        assert line.length >= SETTINGS["illustrative_lines"]["min_length_m"]
        assert "depth" not in item.attributes


def test_out_of_scope_and_wrong_snapshot(catalog, needs):
    for r in needs.values():
        other = r.model_copy(update={"area": "Other site"})
        later = r.model_copy(update={"when": TimeWindow(start=SNAPSHOT + timedelta(days=1))})
        assert catalog.query(other).gaps == ("area",)
        assert catalog.query(later).gaps == ("time",)


def test_unauthorized_layer_cannot_be_read(folder, needs):
    denied = LocalCatalog.from_json(folder / "catalog.json", grants=set())
    result = denied.query(needs["underground_utilities"])
    assert result.gaps == ("unavailable",) and result.blocked
    with pytest.raises(ValueError, match="accessible"):
        read_demo_layer(folder, result)


def test_missing_and_changed_files_fail_closed(catalog, needs):
    match = catalog.query(needs["underground_utilities"])
    with TemporaryDirectory(dir=ROOT) as temporary:
        empty = Path(temporary)
        with pytest.raises(FileNotFoundError):
            read_demo_layer(empty, match)
        (empty / "underground_utilities.gpkg").write_bytes(b"wrong version")
        with pytest.raises(ValueError, match="version"):
            read_demo_layer(empty, match)


def test_demo_is_not_available_as_surveyed_data(catalog, needs):
    for r in needs.values():
        measured = r.model_copy(update={"allowed_statuses": ("measured",)})
        assert catalog.query(measured).gaps == ("status",)


def test_rerun_preserves_snapshot_and_sources(folder):
    versions = {f.name: (file_version(f), f.stat().st_mtime_ns) for f in folder.iterdir()}
    build(folder)
    assert versions == {f.name: (file_version(f), f.stat().st_mtime_ns) for f in folder.iterdir()}
    for role, version in SETTINGS["sources"].items():
        assert file_version(SOURCE / f"{role}.gpkg") == version


def test_reject_unreviewed_source_version(folder):
    with pytest.raises(ValueError, match="source version"):
        read_source("boundary", {**SETTINGS, "sources": {"boundary": "changed"}})
