"""Build independently ranked review lists from verified discovery results."""

from uuid import uuid4, uuid5

from shapely.geometry import mapping

from geospatial_ai.schemas.canonical import LineString, MultiPolygon, Polygon
from geospatial_ai.schemas.conflict import ParkingOverlap
from geospatial_ai.schemas.cross_layer import ComparedGap, CorridorCoverage, CrossLayerSettings
from geospatial_ai.schemas.discovery import DEPENDENCIES, DiscoveryResult
from geospatial_ai.schemas.insight import (
    CRITERIA, EvidenceSource, InsightEvidence, InsightGroup, InsightKind, InsightList,
    InsightMetric, InsightSchema, insight_id_for,
)
from geospatial_ai.spatial.anomaly import BoundaryCrossing


def build_insights(
    discovery: DiscoveryResult, settings: CrossLayerSettings, *,
    boundary_id: str | None, targets_checked: int | None,
    conflicts: tuple[ParkingOverlap, ...], roads: tuple[ComparedGap, ...],
    coverage: CorridorCoverage | None,
    buildings_checked: int | None = None, crossings: tuple[BoundaryCrossing, ...] = (),
) -> InsightList:
    """Reuse raw ranks and geometries. Scope, settings and full metadata live on the list."""
    run_id = uuid4()
    layers = {layer.dataset.role: layer.dataset for layer in discovery.layers}
    readiness = {check.analysis: check for check in discovery.analyses}
    groups: dict[InsightKind, list[InsightSchema]] = {kind: [] for kind in CRITERIA}

    def add(
        kind: InsightKind, title: str, rank: int, subject_role: str, subject_id: str,
        related: dict[str, tuple[str, ...]], metrics: dict[str, InsightMetric],
        geometries: tuple[Polygon | MultiPolygon | LineString, ...],
        limitation: str, next_action: str,
    ) -> None:
        if boundary_id is None or not readiness[kind].available:
            raise ValueError("A finding needs a verified scope and available inputs.")
        insight_id = insight_id_for(discovery.project, kind, layers[subject_role].dataset_id, subject_id)
        references = {"boundary": (boundary_id,), subject_role: (subject_id,), **related}
        sources = tuple(EvidenceSource(
            dataset_id=layers[role].dataset_id, dataset_version=layers[role].dataset_version,
            feature_ids=ids,
        ) for role, ids in references.items())
        simulated = any(layers[role].status == "simulated" for role in references)
        basis = (
            "The walking routes are simulated and have limited coverage." if simulated else
            "The mapped geometry is estimated and has not been field verified."
        )
        groups[kind].append(InsightSchema(
            insight_id=insight_id, kind=kind, title=title, subject_id=subject_id,
            metrics=metrics, criterion=CRITERIA[kind], rank=rank,
            priority="first_review" if rank == 1 else "subsequent_review",
            confidence="illustrative" if simulated else "limited", confidence_basis=basis,
            evidence=InsightEvidence(
                evidence_id=uuid5(run_id, str(insight_id)), run_id=run_id,
                sources=sources, crs=discovery.working_crs, geometries=geometries,
            ),
            limitation=limitation, next_action=next_action,
        ))

    for hit in conflicts:
        add(
            "spatial_conflict", "Parking and building footprints overlap", hit.rank,
            "parking", hit.parking_id, {"buildings": hit.building_ids},
            {
                "overlap_area": InsightMetric(value=hit.overlap_m2, unit="m²"),
                "parking_area_in_scope": InsightMetric(value=hit.parking_in_area_m2, unit="m²"),
                "overlap_share": InsightMetric(value=hit.overlap_percent, unit="%"),
            },
            (hit.overlap_geometry,),
            "A 2D overlap may reflect a covered car park or different survey dates.",
            "Check the footprint dates and verify the parking layout on site.",
        )

    for crossing in crossings:
        outside = crossing.outside.area
        total = crossing.crossing_parts_m2
        polygon_type = Polygon if crossing.outside.geom_type == "Polygon" else MultiPolygon
        add(
            "spatial_anomaly", "Footprint crosses the QTSC boundary", crossing.rank,
            "buildings", crossing.building_id, {},
            {
                "outside_area": InsightMetric(value=outside, unit="m²"),
                "crossing_parts_area": InsightMetric(value=total, unit="m²"),
                "outside_share": InsightMetric(value=100 * outside / total, unit="%"),
            },
            (polygon_type.model_validate(mapping(crossing.outside)),),
            "The highlighted area lies outside the mapped site. Survey dates or alignment may differ.",
            "Check the footprint and site boundary against current survey records.",
        )

    for row in roads:
        gap = row.gap
        if row.gap_rank is not None:
            # Absence is assessed against the entire authorized tree snapshot.
            add(
                "spatial_gap", "Road gaps outside mapped tree buffers", row.gap_rank,
                "roads", gap.seg_id, {"trees": ()},
                {
                    "total_gap": InsightMetric(value=gap.gap_m, unit="m"),
                    "road_length_in_scope": InsightMetric(value=gap.length_in_area_m, unit="m"),
                    "gap_share": InsightMetric(value=gap.gap_percent, unit="%"),
                    "longest_gap": InsightMetric(value=gap.longest_gap_m, unit="m"),
                },
                gap.gap_parts,
                "Distance to mapped tree points does not measure actual shade.",
                "Verify the tree inventory and inspect canopy coverage along the gaps.",
            )
        if row.corridor_rank is not None and row.corridor is not None:
            corridor = row.corridor
            add(
                "cross_layer", "Road gaps near demo walking routes", row.corridor_rank,
                "roads", gap.seg_id, {"trees": (), "pedestrian_routes": corridor.route_ids},
                {"corridor_gap": InsightMetric(value=corridor.length_m, unit="m")},
                corridor.parts,
                "Route proximity does not measure pedestrian demand or actual shade.",
                "Survey walking activity and shade along the highlighted sections.",
            )

    def group(kind: InsightKind) -> InsightGroup:
        # Missing inputs take precedence over an empty target selection.
        count = {"spatial_conflict": targets_checked, "spatial_anomaly": buildings_checked}.get(
            kind, len(roads),
        )
        if discovery.area is not None and all(role in layers for role in DEPENDENCIES[kind]):
            status = "evaluated" if count else "no_targets"
        else:
            status = "blocked"
        items = sorted(groups[kind], key=lambda item: (item.rank, item.subject_id))
        return InsightGroup(kind=kind, criterion=CRITERIA[kind], status=status, items=items)

    return InsightList(
        run_id=run_id, discovery=discovery, settings=settings, coverage=coverage,
        groups=tuple(group(kind) for kind in CRITERIA if kind in readiness),
    )
