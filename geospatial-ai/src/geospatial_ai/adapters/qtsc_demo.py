"""Read the three local 2D demo layers selected through the T08a catalog."""

from hashlib import sha256
from pathlib import Path

import pyogrio
from shapely.geometry import mapping

from geospatial_ai.schemas.canonical import Attribute, CanonicalDataSchema, Provenance
from geospatial_ai.schemas.dataset import DatasetMatch, DatasetMetadata

ROLES = ("boundary", "buildings", "underground_utilities")


def file_version(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read_demo_layer(folder: Path, match: DatasetMatch) -> list[CanonicalDataSchema]:
    """Use one authorized version. A missing file is never an empty layer."""
    if len(match.candidates) != 1:
        raise ValueError("Select exactly one accessible demo dataset.")
    layer, = match.candidates
    if layer.role not in ROLES or layer.role != match.requirement.role:
        raise ValueError("Unexpected demo layer.")
    path = folder / f"{layer.role}.gpkg"
    if file_version(path) != layer.dataset_version:
        raise ValueError("The demo dataset no longer matches the catalog version.")
    return _read_features(path, layer)


def _read_features(path: Path, layer: DatasetMetadata) -> list[CanonicalDataSchema]:
    frame = pyogrio.read_dataframe(path, layer=layer.role)
    if frame.empty or frame.crs is None or frame.crs.to_string() != layer.crs:
        raise ValueError("Missing demo features or incompatible CRS.")
    if set(frame.columns) != {"geometry", *layer.fields}:
        raise ValueError("Unexpected field mapping.")
    if frame.isna().any().any() or frame.geometry.is_empty.any() or frame.geometry.has_z.any():
        raise ValueError("Demo records require complete fields and nonempty 2D geometry.")
    if not frame.geom_type.eq(layer.geometry).all():
        raise ValueError("Unexpected demo geometry type.")
    if not frame.feature_id.is_unique:
        raise ValueError("Duplicate demo feature IDs.")

    features = []
    for row in frame.itertuples():
        origin = Provenance(
            source=layer.source, dataset_id=layer.dataset_id, dataset_version=layer.dataset_version,
            layer=layer.role, source_feature_id=row.source_id, mapping_version="qtsc-demo-v1",
            transformations=[row.method],
        )
        attributes = {}
        if layer.role == "underground_utilities":
            attributes["asset_id"] = Attribute(
                kind="code", value=row.asset_id, source_field="asset_id", status=layer.status,
            )
        features.append(CanonicalDataSchema(
            feature_id=row.feature_id, entity_type=layer.role, geometry=mapping(row.geometry),
            crs=layer.crs, provenance=origin, status=layer.status, attributes=attributes,
        ))
    return features
