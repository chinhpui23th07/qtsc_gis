"""Private B07 scenario. Check local permission pins before exposing derived data."""

import json
from datetime import timedelta
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely
from pydantic import AwareDatetime, Field, TypeAdapter, model_validator

from geospatial_ai.adapters.qtsc_demo import file_version
from geospatial_ai.adapters.qtsc_discovery import ROOT, DiscoveryConfig, discovery_catalog
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.dataset import CatalogSchema, DatasetRequirementSchema, TimeWindow
from geospatial_ai.semantic.catalog import LocalCatalog
from geospatial_ai.spatial.discovery import validate_polygon_layer

SETTINGS = Path("configs/qtsc_tree_demo.json")
GRANTS = Path("configs/qtsc_tree_grants.local.json")
FOLDER = Path("data/demo/qtsc-trees-v1")
SOURCES = ("boundary", "buildings", "parking", "roads", "trees")
HEIGHTS = "qtsc_building_heights"
BUNDLE = "qtsc_tree_demo_manifest"
FIELDS = {
    "sidewalks": {"segment_id": None},
    "survey_zones": {"segment_id": None},
    "buildings": {"building_id": None, "height": "m", "src_h": None},
    "existing_canopy": {"tree_id": None, "center_x": "m", "center_y": "m", "height": "m", "radius": "m"},
    "proposed_canopy": {"tree_id": None, "center_x": "m", "center_y": "m", "height": "m", "radius": "m"},
    "solar_position": {"timestamp": None, "azimuth": "deg", "elevation": "deg"},
}


class TreeScenario(Contract):
    schema_version: Literal["1.0"]
    scenario: Literal["qtsc-trees-v1"]
    project: Literal["QTSC"]
    crs: Literal["EPSG:32648"]
    start: AwareDatetime
    end: AwareDatetime
    sidewalk_width_m: float = Field(gt=0)
    survey_strip_width_m: float = Field(gt=0)
    existing_radius_m: float = Field(gt=0)
    existing_height_m: float = Field(gt=0)
    proposed_radius_m: float = Field(gt=0)
    proposed_height_m: float = Field(gt=0)
    assumptions: tuple[Text, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_period(self) -> Self:
        zone = ZoneInfo("Asia/Ho_Chi_Minh")
        for dt in (self.start, self.end):
            if dt.utcoffset() != dt.astimezone(zone).utcoffset() or dt.second or dt.microsecond:
                raise ValueError("Use local QTSC times on whole minutes.")
        if self.end <= self.start or self.start.date() != self.end.date():
            raise ValueError("Use one increasing local daytime interval.")
        return self

    @property
    def window(self) -> TimeWindow:
        return TimeWindow(start=self.start, end=self.end)

    def instants(self):
        current = self.start
        while current < self.end:
            yield current
            current += timedelta(minutes=1)


def tree_grants(root: Path) -> dict[str, str]:
    path = root / GRANTS
    if not path.is_file():
        return {}
    return TypeAdapter(dict[Text, Text]).validate_json(path.read_bytes())


def source_versions(config: DiscoveryConfig, root: Path) -> dict[str, str]:
    original = json.loads((root / "configs/qtsc_demo.json").read_text())
    heights = original["sources"]["buildings"]
    if config.layers["buildings"].source != f"clean/ready/buildings.gpkg@{heights}":
        raise ValueError("Height source and footprint provenance disagree.")
    return {**{config.layers[r].dataset_id: config.layers[r].dataset_version for r in SOURCES},
            HEIGHTS: heights}


def data_path(folder: Path, role: str) -> Path:
    if role not in FIELDS:
        raise ValueError("Unknown tree scenario role.")
    return folder / (role + (".csv" if role == "solar_position" else ".gpkg"))


def check_table(table: pd.DataFrame, role: str, scenario: TreeScenario) -> None:
    attrs = FIELDS[role]
    expected = set(attrs) if role == "solar_position" else set(attrs) | {"geometry"}
    if table.empty or set(table.columns) != expected or table.isna().any().any():
        raise ValueError("Missing or incomplete scenario fields.")
    ids = table[next(iter(attrs))]
    if not ids.is_unique or not all(isinstance(key, str) and key.strip() for key in ids):
        raise ValueError("Scenario IDs must be unique and nonempty.")
    if role == "solar_position":
        if (list(ids) != [dt.isoformat() for dt in scenario.instants()]
                or not table.azimuth.between(0, 360, inclusive="left").all()
                or not table.elevation.between(0, 90, inclusive="right").all()):
            raise ValueError("Incomplete or invalid daytime samples.")
        return
    validate_polygon_layer(table.geometry)
    if "height" in attrs and not ((table.height > 0) & (table.height < float("inf"))).all():
        raise ValueError("Expected positive finite heights in metres.")
    if role == "buildings" and not table.src_h.isin(["known", "estimate"]).all():
        raise ValueError("Unknown building height provenance.")
    if role.endswith("_canopy"):
        proposed = role == "proposed_canopy"
        radius = scenario.proposed_radius_m if proposed else scenario.existing_radius_m
        height = scenario.proposed_height_m if proposed else scenario.existing_height_m
        centers = gpd.points_from_xy(table.center_x, table.center_y, crs=scenario.crs)
        if ((proposed and len(table) != 1) or not table.height.eq(height).all()
                or not table.radius.eq(radius).all()
                or not table.geometry.geom_equals_exact(
                    gpd.GeoSeries(shapely.buffer(centers, radius, quad_segs=32),
                                  index=table.index, crs=scenario.crs), 1e-7,
                ).all()):
            raise ValueError("Crown dimensions do not match this scenario.")


def read_table(folder: Path, role: str, scenario: TreeScenario):
    path = data_path(folder, role)
    frame = pd.read_csv(path) if role == "solar_position" else pyogrio.read_dataframe(path, layer=role)
    check_table(frame, role, scenario)
    return frame


def tree_catalog(config: DiscoveryConfig, grants: set[tuple[str, str]], root: Path = ROOT) -> LocalCatalog:
    """Require both the approved bundle fingerprint and all upstream read permissions."""
    folder = root / FOLDER
    if not folder.exists():
        return discovery_catalog(config, grants=grants, root=root)
    allowed = tree_grants(root)
    empty = LocalCatalog(CatalogSchema(schema_version="1.0", datasets=()), grants=set())
    manifest = folder / "manifest.json"
    if not allowed.get(BUNDLE) or file_version(manifest) != allowed[BUNDLE]:
        return empty
    versions = source_versions(config, root)
    if allowed.get(HEIGHTS) != versions[HEIGHTS] or any(
        (key, value) not in grants for key, value in versions.items() if key != HEIGHTS
    ):
        return empty
    upstream = discovery_catalog(config, grants=grants, root=root)
    for role in SOURCES:
        matches = upstream.query(config.requirement(role)).candidates
        if len(matches) != 1 or matches[0].dataset_id != config.layers[role].dataset_id:
            return empty
    info = json.loads(manifest.read_text())
    if (info["sources"] != versions or info["settings_sha256"] != file_version(root / SETTINGS)
            or info["discovery_sha256"] != file_version(root / "configs/qtsc_discovery.json")):
        return empty
    schema = CatalogSchema.model_validate(info["catalog"])
    if {layer.role for layer in schema.datasets} != set(FIELDS) or len(schema.datasets) != len(FIELDS):
        raise ValueError("Incomplete tree scenario catalog.")
    # A signed-off manifest pins the exact file contents. No fallback to another version.
    visible = set()
    for layer in schema.datasets:
        path = data_path(folder, layer.role)
        if path.is_file() and file_version(path) == layer.dataset_version:
            visible.add((layer.dataset_id, layer.dataset_version))
    return LocalCatalog(schema, grants=visible)


def tree_requirement(role: str, when: TimeWindow, config: DiscoveryConfig) -> DatasetRequirementSchema:
    if role not in FIELDS:
        raise LookupError("Unsupported tree scenario input.")
    if role == "solar_position" and any(
        instant and (instant.second or instant.microsecond) for instant in (when.start, when.end)
    ):
        raise LookupError("Solar samples are defined at whole minutes.")
    table = role == "solar_position"
    return DatasetRequirementSchema(
        role=role, fields=FIELDS[role], when=when, area=config.project,
        geometries=("Table",) if table else ("Polygon", "MultiPolygon"),
        crs=None if table else config.working_crs, allowed_statuses=("estimated", "simulated"),
    )


def read_tree_layer(role: str, when: TimeWindow, *, grants: set[tuple[str, str]],
                    config: DiscoveryConfig, root: Path = ROOT):
    """Read only an authorized, versioned demo layer covering the requested time."""
    request = tree_requirement(role, when, config)
    catalog = tree_catalog(config, grants, root)
    table = role == "solar_position"
    matches = catalog.query(request).candidates
    if len(matches) != 1 or matches[0].dataset_id != "qtsc_tree_demo_" + role:
        raise LookupError("The requested tree scenario input is unavailable.")
    settings = TreeScenario.model_validate_json((root / SETTINGS).read_bytes())
    records = read_table(root / FOLDER, role, settings)
    if table:
        clock = pd.to_datetime(records.timestamp)
        mask = clock.eq(when.start) if when.end is None else (clock.ge(when.start) & clock.lt(when.end))
        records = records.loc[mask].reset_index(drop=True)
        if records.empty:
            raise LookupError("No solar samples cover this request.")
    return matches[0], records
