"""Browser-safe B06 discovery. Never serialize catalog paths or projected coordinates."""

from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import AwareDatetime, Field, StrictBool, TypeAdapter
from pyproj import Transformer
from pyproj.exceptions import ProjError
from shapely import orient_polygons, transform
from shapely.errors import GEOSException
from shapely.geometry import mapping, shape

from geospatial_ai.insights.opportunity import survey_plan
from geospatial_ai.orchestration.discovery import discover_qtsc_scan
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.cross_layer import CorridorCoverage
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.schemas.insight import (
    Criterion, EvidenceSource, InsightKind, InsightList, InsightMetric,
)
from geospatial_ai.schemas.opportunity import SurveyPlan
from geospatial_ai.schemas.sensitivity import (
    Objective, RankComparison, SensitivityResult, SensitivityRow,
)

from .contracts import Feature, FeatureCollection


class ScanRequest(Contract):
    request_id: Text = Field(max_length=100)
    selection: DiscoveryRequest
    objective: Objective = "total_gap"
    tree_radius_m: Literal[10, 15, 20] = 10
    corridor_radius_m: Literal[5, 10, 15, 20] = 10
    compare_radii: StrictBool = False
    include_boundary_checks: StrictBool = False


class WebInsight(Contract):
    insight_id: UUID
    evidence_id: UUID
    title: str
    subject_id: str
    rank: int
    priority: str
    metrics: dict[str, InsightMetric]
    confidence: str
    confidence_basis: str
    limitation: str
    next_action: str
    sources: tuple[EvidenceSource, ...]
    feature_ids: list[str]


class WebGroup(Contract):
    kind: InsightKind
    criterion: Criterion
    status: Literal["blocked", "no_targets", "evaluated"]
    blockers: tuple[str, ...]
    items: list[WebInsight]


class WebSensitivity(Contract):
    objective: Objective
    rows: tuple[SensitivityRow, ...]
    comparisons: tuple[RankComparison, ...]
    limitation: str


class ScanResponse(Contract):
    schema_version: Literal["1.0"] = "1.0"
    request_id: str
    run_id: UUID
    snapshot: AwareDatetime
    objective: Objective
    tree_radius_m: int
    corridor_radius_m: int
    area_m2: float | None
    area_blocker: str | None
    clipped: bool
    groups: list[WebGroup]
    coverage: CorridorCoverage | None
    sensitivity: WebSensitivity | None
    survey: SurveyPlan | None = None
    geojson: FeatureCollection


def present_scan(body: ScanRequest, report: InsightList,
                 sensitivity: SensitivityResult | None) -> ScanResponse:
    to_web = Transformer.from_crs(report.discovery.working_crs, "EPSG:4326", always_xy=True)
    area = report.discovery.area
    features = []
    if area:
        boundary = orient_polygons(shape(area.geometry.model_dump()))
        features.append(Feature(id="scope", geometry=mapping(boundary), properties={"kind": "boundary"}))

    readiness = {a.analysis: a for a in report.discovery.analyses}
    groups = []
    for group in report.groups:
        items = []
        for item in group.items:
            ev = item.evidence
            feature_ids = []
            for i, geometry in enumerate(ev.geometries):
                key = f"{ev.evidence_id}:{i}"
                part = shape(geometry.model_dump())
                web = orient_polygons(transform(part, to_web.transform, interleaved=False))
                features.append(Feature(
                    id=key, geometry=mapping(web),
                    properties={"kind": group.kind, "evidence_id": str(ev.evidence_id)},
                ))
                feature_ids.append(key)
            items.append(WebInsight(
                insight_id=item.insight_id, evidence_id=ev.evidence_id, title=item.title,
                subject_id=item.subject_id, rank=item.rank, priority=item.priority,
                metrics=item.metrics, confidence=item.confidence, confidence_basis=item.confidence_basis,
                limitation=item.limitation, next_action=item.next_action, sources=ev.sources,
                feature_ids=feature_ids,
            ))
        groups.append(WebGroup(
            kind=group.kind, criterion=group.criterion, status=group.status,
            blockers=readiness[group.kind].blockers, items=items,
        ))
    groups.sort(key=lambda group: group.criterion != body.objective)
    return ScanResponse(
        request_id=body.request_id, run_id=report.run_id, snapshot=report.discovery.snapshot,
        objective=body.objective, tree_radius_m=body.tree_radius_m,
        corridor_radius_m=body.corridor_radius_m, area_m2=area.area_m2 if area else None,
        clipped=bool(area and area.clipped), area_blocker=report.discovery.area_blocker,
        groups=groups, coverage=report.coverage, geojson=FeatureCollection(features=features),
        survey=survey_plan(report, body.objective),
        sensitivity=WebSensitivity(
            objective=sensitivity.settings.objective, rows=sensitivity.rows,
            comparisons=sensitivity.comparisons, limitation=sensitivity.limitation,
        ) if sensitivity else None,
    )


def read_grants(root: Path) -> set[tuple[str, str]]:
    path = root / "configs/qtsc_discovery_grants.local.json"
    return set(TypeAdapter(dict[Text, Text]).validate_json(path.read_bytes()).items())


def evaluate_scan(body: ScanRequest, root: Path) -> tuple[ScanResponse, InsightList]:
    try:
        report, sensitivity = discover_qtsc_scan(
            body.selection, root=root, grants=read_grants(root),
            tree_radius_m=body.tree_radius_m, corridor_radius_m=body.corridor_radius_m,
            compare=body.objective if body.compare_radii else None,
            include_boundary_checks=body.include_boundary_checks,
        )
        return present_scan(body, report, sensitivity), report
    except (OSError, ValueError, LookupError, ProjError, GEOSException) as exc:
        raise HTTPException(503, "The local discovery data or configuration is unavailable.") from exc
