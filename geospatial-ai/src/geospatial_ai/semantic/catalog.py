"""Read-only lookup against a trusted local catalog and server-side grants."""

from pathlib import Path
from typing import Protocol

from geospatial_ai.schemas.dataset import (
    CatalogSchema, DatasetMatch, DatasetMetadata, DatasetRequirementSchema,
)


class Catalog(Protocol):
    def query(self, requirement: DatasetRequirementSchema) -> DatasetMatch: ...


def _gaps(need: DatasetRequirementSchema, layer: DatasetMetadata) -> list[str]:
    gaps = []
    if layer.geometry not in need.geometries:
        gaps.append("geometry")
    if layer.crs != need.crs:
        gaps.append("crs")
    for field, unit in need.fields.items():
        if field not in layer.fields:
            gaps.append(f"field:{field}")
        elif layer.fields[field] != unit:
            gaps.append(f"unit:{field}")
    if need.area not in layer.areas:
        gaps.append("area")
    if layer.coverage is None or not layer.coverage.covers(need.when):
        gaps.append("time")
    if layer.status not in need.allowed_statuses:
        gaps.append("status")
    if layer.quality != "usable":
        gaps.append("quality")
    if need.source is not None and layer.source != need.source:
        gaps.append("source")
    if need.dataset_version is not None and layer.dataset_version != need.dataset_version:
        gaps.append("version")
    return gaps


class LocalCatalog:
    """Construct per access context. Unlisted versions are invisible to queries."""

    def __init__(self, catalog: CatalogSchema, *, grants: set[tuple[str, str]]):
        self._visible = tuple(
            d.model_copy(deep=True) for d in catalog.datasets
            if (d.dataset_id, d.dataset_version) in grants
        )

    @classmethod
    def from_json(cls, path: Path, *, grants: set[tuple[str, str]]) -> "LocalCatalog":
        return cls(CatalogSchema.model_validate_json(path.read_bytes()), grants=grants)

    def query(self, requirement: DatasetRequirementSchema) -> DatasetMatch:
        candidates = []
        gaps = set()
        for layer in self._visible:
            if layer.role != requirement.role:
                continue
            problems = _gaps(requirement, layer)
            if problems:
                gaps.update(problems)
            else:
                candidates.append(layer.model_copy(deep=True))
        return DatasetMatch(
            requirement=requirement, candidates=tuple(candidates),
            gaps=() if candidates else tuple(sorted(gaps or {"unavailable"})),
        )
