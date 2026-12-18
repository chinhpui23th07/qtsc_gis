"""Read pinned QTSC discovery data only after a per-request T08a lookup."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Literal

import geopandas as gpd
import pyogrio
from pydantic import AwareDatetime, Field
from pyogrio.errors import DataLayerError, DataSourceError
from shapely import has_m
from shapely.errors import GEOSException
from shapely.geometry import shape

from geospatial_ai.adapters.qtsc_demo import file_version, read_demo_layer
from geospatial_ai.schemas._base import Contract, DataStatus, Text
from geospatial_ai.schemas.dataset import (
    CatalogSchema, DatasetMetadata, DatasetRequirementSchema, GeometryKind, TimeWindow,
)
from geospatial_ai.semantic.catalog import LocalCatalog

ROOT = Path(__file__).resolve().parents[3]
DEMO = Path("data/demo/qtsc-v1")
DEMO_ROLES = ("boundary", "buildings")


class LayerSpec(Contract):
    dataset_id: Text
    dataset_version: str = Field(pattern=r"^[0-9a-f]{64}$")
    source: Text
    geometry: GeometryKind
    crs: Literal["EPSG:4326", "EPSG:32648"]
    id_field: Text
    status: DataStatus


class DiscoveryConfig(Contract):
    schema_version: Literal["1.0"]
    project: Text
    snapshot: AwareDatetime
    working_crs: Literal["EPSG:32648"]
    layers: dict[Text, LayerSpec]

    def requirement(self, role: str) -> DatasetRequirementSchema:
        spec = self.layers[role]
        return DatasetRequirementSchema(
            role=role, geometries=(spec.geometry,), fields={spec.id_field: None},
            area=self.project, when=TimeWindow(start=self.snapshot), crs=spec.crs,
            source=spec.source, dataset_version=spec.dataset_version,
            allowed_statuses=(spec.status,),
        )


def load_config(root: Path = ROOT) -> DiscoveryConfig:
    return DiscoveryConfig.model_validate_json((root / "configs/qtsc_discovery.json").read_bytes())


def discovery_catalog(config: DiscoveryConfig, *, grants: set[tuple[str, str]],
                      root: Path = ROOT) -> LocalCatalog:
    """The inventory describes sources, never grants access to them."""
    try:
        demo = CatalogSchema.model_validate_json((root / DEMO / "catalog.json").read_bytes())
        datasets = [d for d in demo.datasets if d.role in DEMO_ROLES]
    except (OSError, ValueError):
        datasets = []
    for role, spec in config.layers.items():
        if role not in DEMO_ROLES:
            datasets.append(DatasetMetadata(
                **spec.model_dump(exclude={"id_field"}), role=role, fields={spec.id_field: None},
                areas=(config.project,), coverage=TimeWindow(start=config.snapshot), quality="usable",
            ))
    return LocalCatalog(CatalogSchema(schema_version="1.0", datasets=datasets), grants=grants)


def _routes(pattern: Path, version: str) -> gpd.GeoSeries:
    # Bind the derived IDs to both the filenames and their content.
    digest = sha256()
    records = {}
    for path in sorted(pattern.parent.glob(pattern.name)):
        data = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + sha256(data).digest())
        records[path.name] = data
    if not records:
        raise FileNotFoundError("The requested collection is unavailable.")
    if digest.hexdigest() != version:
        raise ValueError("Unverified route collection.")
    lines = {}
    for name, data in records.items():
        collection = json.loads(data)
        feature, = collection["features"]
        props = feature["properties"]
        if (collection["type"] != "FeatureCollection" or "crs" in collection
                or feature["type"] != "Feature" or props["units"] != "WGS84"
                or props["source"] != "qtsc-traffic-route"):
            raise ValueError("Unexpected route metadata.")
        lines[name] = shape(feature["geometry"])
    return gpd.GeoSeries(lines, crs="EPSG:4326")


def _read_source(root: Path, layer: DatasetMetadata, key: str) -> gpd.GeoSeries:
    path = root / layer.source
    if layer.role == "pedestrian_routes":
        return _routes(path, layer.dataset_version)
    if file_version(path) != layer.dataset_version:
        raise ValueError("Unverified source version.")
    frame = pyogrio.read_dataframe(path, columns=[key])
    if key not in frame:
        raise ValueError("Missing identifier field.")
    return frame.set_index(key).geometry


def read_layer(config: DiscoveryConfig, catalog: LocalCatalog, role: str,
               root: Path = ROOT) -> tuple[DatasetMetadata, gpd.GeoSeries]:
    """Return complete, validated 2D geometry indexed by source ID in project metres."""
    spec = config.layers[role]
    match = catalog.query(config.requirement(role))
    if len(match.candidates) != 1 or match.candidates[0].dataset_id != spec.dataset_id:
        raise LookupError("No unique authorized dataset matches the required snapshot.")
    layer, = match.candidates
    try:
        if role in DEMO_ROLES:
            rows = read_demo_layer(root / DEMO, match)
            geometry = gpd.GeoSeries(
                [shape(row.geometry.model_dump()) for row in rows],
                index=[row.provenance.source_feature_id for row in rows], crs=layer.crs,
            )
        else:
            geometry = _read_source(root, layer, spec.id_field)
    except (DataLayerError, DataSourceError, GEOSException) as exc:
        raise ValueError("Cannot decode the input layer.") from exc

    if geometry.empty:
        raise ValueError("Empty source.")
    if (not geometry.index.is_unique
            or any(not isinstance(key, str) or not key.strip() for key in geometry.index)):
        raise ValueError("Invalid or duplicate source IDs.")
    if geometry.crs is None or geometry.crs.to_string() != layer.crs:
        raise ValueError("Incompatible CRS.")
    if (not geometry.geom_type.eq(layer.geometry).all() or geometry.has_z.any()
            or has_m(geometry.array).any() or geometry.is_empty.any() or not geometry.is_valid.all()):
        raise ValueError("Invalid 2D geometry.")
    if layer.crs == "EPSG:4326":
        west, south, east, north = geometry.total_bounds
        if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
            raise ValueError("Invalid longitude or latitude.")
        geometry = geometry.to_crs(config.working_crs)
        if not geometry.is_valid.all():
            raise ValueError("Invalid projected geometry.")
    return layer, geometry
