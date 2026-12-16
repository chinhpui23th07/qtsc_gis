"""Versioned discovery findings. Resolve source references within one result only."""

from json import dumps
from math import fsum, isclose
from typing import Literal, Self
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field, model_validator
from shapely.geometry import shape

from ._base import Contract, Text
from .canonical import LineString, MultiPolygon, Polygon
from .cross_layer import CorridorCoverage, CrossLayerSettings
from .discovery import DEPENDENCIES, DiscoveryResult

InsightKind = Literal["spatial_conflict", "spatial_gap", "cross_layer", "spatial_anomaly"]
Criterion = Literal["overlap_area", "total_gap", "corridor_gap", "outside_area"]
CRITERIA: dict[InsightKind, Criterion] = {
    "spatial_conflict": "overlap_area",
    "spatial_gap": "total_gap",
    "cross_layer": "corridor_gap",
    "spatial_anomaly": "outside_area",
}
METRIC_UNITS = {
    "spatial_conflict": {"overlap_area": "m²", "parking_area_in_scope": "m²", "overlap_share": "%"},
    "spatial_gap": {"total_gap": "m", "road_length_in_scope": "m", "gap_share": "%", "longest_gap": "m"},
    "cross_layer": {"corridor_gap": "m"},
    "spatial_anomaly": {"outside_area": "m²", "crossing_parts_area": "m²", "outside_share": "%"},
}
SHARE_FIELDS = {
    "spatial_conflict": ("parking_area_in_scope", "overlap_share"),
    "spatial_gap": ("road_length_in_scope", "gap_share"),
    "spatial_anomaly": ("crossing_parts_area", "outside_share"),
}


def insight_id_for(project: str, kind: InsightKind, dataset_id: str, subject_id: str) -> UUID:
    """Identify the same subject and objective across independent runs."""
    return uuid5(NAMESPACE_URL, dumps([project, kind, dataset_id, subject_id]))


class InsightMetric(Contract):
    value: float = Field(ge=0)
    unit: Literal["m", "m²", "%"]


class EvidenceSource(Contract):
    """The full metadata and source location are held once in discovery.layers."""

    dataset_id: Text
    dataset_version: Text
    feature_ids: tuple[Text, ...] = ()


class InsightEvidence(Contract):
    evidence_id: UUID
    run_id: UUID
    sources: tuple[EvidenceSource, ...] = Field(min_length=1)
    crs: Literal["EPSG:32648"]
    geometries: tuple[Polygon | MultiPolygon | LineString, ...] = Field(min_length=1)


class InsightSchema(Contract):
    schema_version: Literal["1.0"] = "1.0"
    insight_id: UUID
    kind: InsightKind
    title: Text
    subject_id: Text
    metrics: dict[Text, InsightMetric]
    criterion: Criterion
    rank: int = Field(ge=1)
    priority: Literal["first_review", "subsequent_review"]
    confidence: Literal["limited", "illustrative"]
    confidence_basis: Text
    evidence: InsightEvidence
    limitation: Text
    next_action: Text

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        if self.criterion != CRITERIA[self.kind] or {
            key: metric.unit for key, metric in self.metrics.items()
        } != METRIC_UNITS[self.kind]:
            raise ValueError("Metrics and units must match the objective.")
        if (self.rank == 1) != (self.priority == "first_review"):
            raise ValueError("Review order must reflect rank within the group.")
        metric = self.metrics[self.criterion]
        area = metric.unit == "m²"
        if metric.value <= 0:
            raise ValueError("Expected a positive ranking metric.")
        measures = []
        for part in self.evidence.geometries:
            if isinstance(part, LineString) == area:
                raise ValueError("Incompatible evidence geometry.")
            geom = shape(part.model_dump())
            if not geom.is_valid or geom.has_z or geom.is_empty:
                raise ValueError("Expected valid 2D evidence.")
            measures.append(geom.area if area else geom.length)
        if not isclose(fsum(measures), metric.value, rel_tol=1e-10, abs_tol=1e-8):
            raise ValueError("Evidence and ranking metric disagree.")
        if self.kind == "spatial_gap" and not isclose(
            max(measures), self.metrics["longest_gap"].value, abs_tol=1e-8,
        ):
            raise ValueError("Longest gap disagrees with the evidence.")
        if self.kind in SHARE_FIELDS:
            total_key, share_key = SHARE_FIELDS[self.kind]
            denominator = self.metrics[total_key].value
            share = self.metrics[share_key].value
            if (not denominator or share > 100
                    or not isclose(share, 100 * metric.value / denominator, abs_tol=1e-7)):
                raise ValueError("Inconsistent percentage within the selection.")
        return self


class InsightGroup(Contract):
    kind: InsightKind
    criterion: Criterion
    status: Literal["blocked", "no_targets", "evaluated"]
    items: tuple[InsightSchema, ...] = ()

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.criterion != CRITERIA[self.kind] or (self.items and self.status != "evaluated"):
            raise ValueError("Incompatible group criterion or status.")
        previous = None
        rank = 0
        for position, item in enumerate(self.items, 1):
            if item.kind != self.kind:
                raise ValueError("Findings must belong to the same group.")
            value = item.metrics[self.criterion].value
            if previous is None or value < previous:
                rank = position
            if (previous is not None and value > previous) or item.rank != rank:
                raise ValueError("Inconsistent order or tie rank.")
            previous = value
        return self


class InsightList(Contract):
    schema_version: Literal["1.0"] = "1.0"
    run_id: UUID
    discovery: DiscoveryResult
    settings: CrossLayerSettings
    coverage: CorridorCoverage | None = None
    groups: tuple[InsightGroup, ...]

    @model_validator(mode="after")
    def check_references(self) -> Self:
        layers = {(layer.dataset.dataset_id, layer.dataset.dataset_version): layer.dataset
                  for layer in self.discovery.layers}
        ids, evidence_ids = set(), set()
        if len({group.kind for group in self.groups}) != len(self.groups):
            raise ValueError("Duplicate insight group.")
        for group in self.groups:
            for item in group.items:
                evidence = item.evidence
                if self.discovery.area is None or evidence.run_id != self.run_id:
                    raise ValueError("Evidence must belong to the current run and scope.")
                if item.insight_id in ids or evidence.evidence_id in evidence_ids:
                    raise ValueError("Duplicate finding or evidence ID.")
                ids.add(item.insight_id)
                evidence_ids.add(evidence.evidence_id)
                sources = [layers.get((s.dataset_id, s.dataset_version)) for s in evidence.sources]
                if tuple(s.role if s else None for s in sources) != ("boundary", *DEPENDENCIES[group.kind]):
                    raise ValueError("Evidence requires the correct source versions.")
                if evidence.sources[1].feature_ids != (item.subject_id,):
                    raise ValueError("Evidence does not match the subject.")
                expected_id = insight_id_for(
                    self.discovery.project, item.kind, evidence.sources[1].dataset_id, item.subject_id,
                )
                if item.insight_id != expected_id or evidence.evidence_id != uuid5(self.run_id, str(expected_id)):
                    raise ValueError("Identity does not match this subject and run.")
                simulated = any(s.status == "simulated" for s in sources)
                if simulated != (item.confidence == "illustrative"):
                    raise ValueError("Confidence must reflect simulated inputs.")
        return self

    def resolve(self, evidence_id: UUID, *, grants: set[tuple[str, str]]) -> InsightSchema:
        """Recheck access before returning an item selected from this run."""
        for group in self.groups:
            for item in group.items:
                evidence = item.evidence
                if evidence.evidence_id == evidence_id and all(
                    (s.dataset_id, s.dataset_version) in grants for s in evidence.sources
                ):
                    return item
        raise LookupError("Evidence is unavailable.")
