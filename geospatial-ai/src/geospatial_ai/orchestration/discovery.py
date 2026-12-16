"""Check discovery inputs and run selected analyses on the same authorized data."""

from pathlib import Path
from uuid import uuid4

from geopandas import GeoSeries
from shapely import MultiPolygon, Polygon

from geospatial_ai.adapters.qtsc_discovery import (
    ROOT, DiscoveryConfig, discovery_catalog, load_config, read_layer,
)
from geospatial_ai.insights.cross_layer import compare_gaps, explain_comparison
from geospatial_ai.insights.discovery import build_insights
from geospatial_ai.insights.sensitivity import build_sensitivity
from geospatial_ai.schemas.conflict import ConflictResult
from geospatial_ai.schemas.cross_layer import CrossLayerResult, CrossLayerSettings
from geospatial_ai.schemas.dataset import DatasetMetadata
from geospatial_ai.schemas.discovery import (
    DEFAULT_DEPENDENCIES, DEPENDENCIES, AnalysisReadiness, AvailableLayer, DiscoveryRequest, DiscoveryResult,
)
from geospatial_ai.schemas.gap import GapResult, GapSettings
from geospatial_ai.schemas.insight import InsightList
from geospatial_ai.schemas.sensitivity import (
    TREE_RADII_M, Objective, SensitivityResult, SensitivitySettings,
)
from geospatial_ai.semantic.catalog import LocalCatalog
from geospatial_ai.spatial.anomaly import boundary_crossings
from geospatial_ai.spatial.conflict import parking_overlaps
from geospatial_ai.spatial.cross_layer import (
    measure_corridors, measure_prepared_corridors, prepare_corridors,
)
from geospatial_ai.spatial.discovery import select_area
from geospatial_ai.spatial.gap import road_gaps

UNAVAILABLE = "A required input is unavailable for this snapshot."
INVALID = "A required input failed version or data validation."
NO_COVERAGE = "A required input has no features within the project."
NO_TARGET = "No target features intersect the selected area."
PreparedArea = tuple[DiscoveryResult, Polygon | MultiPolygon | None, dict[str, GeoSeries]]


def _prepare_area(
    request: DiscoveryRequest, config: DiscoveryConfig, catalog: LocalCatalog,
    root: Path, dependencies: dict[str, tuple[str, ...]],
) -> PreparedArea:
    """Never include hidden dataset names, catalog diagnostics or paths in blockers."""
    layers = []
    problems = {}
    area = None
    surface = None
    inputs = {}

    def result(blocker: str | None = None) -> PreparedArea:
        analyses = []
        for analysis, roles in dependencies.items():
            reasons = (blocker,) if blocker else tuple(dict.fromkeys(
                problems[role] for role in roles if role in problems
            ))
            analyses.append(AnalysisReadiness(
                analysis=analysis, available=not reasons, blockers=reasons,
            ))
        discovery = DiscoveryResult(
            project=config.project, snapshot=config.snapshot, working_crs=config.working_crs,
            request=request, area=area, area_blocker=blocker, layers=layers, analyses=analyses,
        )
        return discovery, surface, inputs

    def load(role: str) -> tuple[DatasetMetadata, GeoSeries] | None:
        try:
            return read_layer(config, catalog, role, root)
        except (LookupError, FileNotFoundError, PermissionError):
            problems[role] = UNAVAILABLE
        except (OSError, ValueError):
            problems[role] = INVALID
        return None

    boundary = load("boundary")
    if boundary is None:
        return result(problems["boundary"])
    metadata, geometries = boundary
    if len(geometries) != 1:
        return result(INVALID)
    site = geometries.iloc[0]
    selection = select_area(request, site, config.working_crs)
    if selection is None:
        return result("The selection has no positive area inside the project.")
    area, surface = selection
    inputs["boundary"] = geometries
    layers.append(AvailableLayer(
        dataset=metadata, id_field=config.layers["boundary"].id_field,
        total_features=1, candidates_in_area=1,
    ))
    for role in dict.fromkeys(r for roles in dependencies.values() for r in roles):
        data = load(role)
        if data is None:
            continue
        metadata, geometries = data
        if not geometries.intersects(site).any():
            problems[role] = NO_COVERAGE
            continue
        count = int(geometries.intersects(surface).sum())
        inputs[role] = geometries
        layers.append(AvailableLayer(
            dataset=metadata, id_field=config.layers[role].id_field,
            total_features=len(geometries), candidates_in_area=count,
        ))
        # Nearby trees and routes outside the selection can still influence a buffer.
        if count == 0 and role in ("parking", "roads"):
            problems[role] = NO_TARGET
    return result()


def discover_area(request: DiscoveryRequest, *, config: DiscoveryConfig,
                  catalog: LocalCatalog, root: Path = ROOT) -> DiscoveryResult:
    discovery, _, _ = _prepare_area(request, config, catalog, root, DEFAULT_DEPENDENCIES)
    return discovery


def _prepare_analysis(request: DiscoveryRequest, analysis: str, grants: set[tuple[str, str]],
                      root: Path) -> PreparedArea:
    config = load_config(root)
    catalog = discovery_catalog(config, grants=grants, root=root)
    roles = DEPENDENCIES[analysis]
    discovery, surface, inputs = _prepare_area(
        request, config, catalog, root, {analysis: roles},
    )
    # An incomplete input set blocks measurement even if no target is visible.
    if not all(role in inputs for role in roles):
        return discovery, None, {}
    return discovery, surface, inputs


def discover_qtsc_conflicts(request: DiscoveryRequest, *, grants: set[tuple[str, str]],
                            root: Path = ROOT) -> ConflictResult:
    """Run only the conflict scan, checking the application's current grants each time."""
    discovery, surface, inputs = _prepare_analysis(request, "spatial_conflict", grants, root)
    if surface is None:
        return ConflictResult(discovery=discovery, status="blocked", targets_checked=None)
    if not discovery.analyses[0].available:
        return ConflictResult(discovery=discovery, status="no_targets", targets_checked=0)
    checked, findings = parking_overlaps(surface, inputs["parking"], inputs["buildings"])
    return ConflictResult(
        discovery=discovery, status="evaluated" if checked else "no_targets",
        targets_checked=checked, findings=findings,
    )


def discover_qtsc_gaps(request: DiscoveryRequest, *, grants: set[tuple[str, str]],
                       radius_m: float = 10.0, root: Path = ROOT) -> GapResult:
    """Measure proximity to mapped points for the selected area and snapshot."""
    settings = GapSettings(radius_m=radius_m)
    discovery, surface, inputs = _prepare_analysis(request, "spatial_gap", grants, root)
    if surface is None:
        return GapResult(discovery=discovery, settings=settings, status="blocked")
    segments = road_gaps(surface, inputs["roads"], inputs["trees"], settings)
    return GapResult(
        discovery=discovery, settings=settings, segments=segments,
        status="evaluated" if segments else "no_targets",
        limitation="Mapped tree proximity does not establish canopy cover or actual shade.",
    )


def discover_qtsc_cross_layer(
    request: DiscoveryRequest, *, grants: set[tuple[str, str]], tree_radius_m: float = 10.0,
    corridor_radius_m: float = 10.0, root: Path = ROOT,
) -> CrossLayerResult:
    """Compare both objectives on a single selection and authorized snapshot."""
    settings = CrossLayerSettings(radius_m=tree_radius_m, corridor_radius_m=corridor_radius_m)
    config = load_config(root)
    catalog = discovery_catalog(config, grants=grants, root=root)
    discovery, surface, inputs = _prepare_area(
        request, config, catalog, root,
        {key: DEPENDENCIES[key] for key in ("spatial_gap", "cross_layer")},
    )
    if surface is None or not all(role in inputs for role in DEPENDENCIES["spatial_gap"]):
        return CrossLayerResult(
            discovery=discovery, settings=settings, status="blocked",
            explanation="The selected area or a required input is unavailable.",
        )
    gaps = road_gaps(surface, inputs["roads"], inputs["trees"], settings)
    if not gaps:
        return CrossLayerResult(
            discovery=discovery, settings=settings, status="no_targets",
            explanation="No road centreline has positive length inside the selection.",
        )
    if "pedestrian_routes" not in inputs:
        return CrossLayerResult(
            discovery=discovery, settings=settings, status="partial",
            segments=compare_gaps(gaps, None),
            explanation="Only total gap lengths can be ranked. A comparison input is unavailable.",
            limitation="Mapped tree proximity does not establish canopy cover or actual shade.",
        )
    overlaps, coverage = measure_corridors(surface, gaps, inputs["pedestrian_routes"], settings)
    rows = compare_gaps(gaps, overlaps)
    return CrossLayerResult(
        discovery=discovery, settings=settings, status="evaluated", segments=rows,
        coverage=coverage, explanation=explain_comparison(rows, settings.corridor_radius_m),
        limitation=(
            "Demo walking routes have limited coverage and do not measure pedestrian traffic. "
            "A zero overlap does not imply no pedestrians. Tree proximity does not measure shade."
        ),
    )


def discover_qtsc_insights(
    request: DiscoveryRequest, *, grants: set[tuple[str, str]], tree_radius_m: float = 10.0,
    corridor_radius_m: float = 10.0, root: Path = ROOT,
) -> InsightList:
    report, _ = discover_qtsc_scan(
        request, grants=grants, tree_radius_m=tree_radius_m,
        corridor_radius_m=corridor_radius_m, root=root,
    )
    return report


def discover_qtsc_scan(
    request: DiscoveryRequest, *, grants: set[tuple[str, str]], tree_radius_m: float,
    corridor_radius_m: float, compare: Objective | None = None, include_boundary_checks: bool = False,
    root: Path = ROOT,
) -> tuple[InsightList, SensitivityResult | None]:
    """Use one authorized snapshot and compute each distinct measurement once."""
    settings = CrossLayerSettings(radius_m=tree_radius_m, corridor_radius_m=corridor_radius_m)
    config = load_config(root)
    catalog = discovery_catalog(config, grants=grants, root=root)
    dependencies = DEPENDENCIES if include_boundary_checks else DEFAULT_DEPENDENCIES
    discovery, area, inputs = _prepare_area(request, config, catalog, root, dependencies)
    ready = {check.analysis for check in discovery.analyses if check.available}
    buildings_checked, crossings = None, ()
    if area is not None and "spatial_anomaly" in ready:
        buildings_checked, crossings = boundary_crossings(
            inputs["boundary"].iloc[0], area, inputs["buildings"],
        )
    checked, conflicts, rows, coverage = None, (), (), None
    if area is not None and "spatial_conflict" in ready:
        checked, conflicts = parking_overlaps(area, inputs["parking"], inputs["buildings"])
    corridors, sensitivity = None, None
    if area is not None and "spatial_gap" in ready:
        gaps = road_gaps(area, inputs["roads"], inputs["trees"], settings)
        overlaps = None
        if gaps and "cross_layer" in ready:
            corridors = prepare_corridors(
                area, inputs["pedestrian_routes"], settings.corridor_radius_m, settings.quad_segs,
            )
            overlaps, coverage = measure_prepared_corridors(gaps, corridors)
        rows = compare_gaps(gaps, overlaps)
        if rows and (compare == "total_gap" or (compare == "corridor_gap" and corridors is not None)):
            fixed = corridors if compare == "corridor_gap" else None
            options = SensitivitySettings(
                objective=compare, corridor_radius_m=corridor_radius_m if fixed else None,
            )
            scenarios = {}
            for radius in TREE_RADII_M:
                if radius == settings.radius_m:
                    scenarios[radius] = rows
                    continue
                other = road_gaps(area, inputs["roads"], inputs["trees"], GapSettings(radius_m=radius))
                portions = measure_prepared_corridors(other, fixed)[0] if fixed else None
                scenarios[radius] = compare_gaps(other, portions)
            sensitivity = build_sensitivity(discovery, options, scenarios)
    report = build_insights(
        discovery, settings, boundary_id=inputs["boundary"].index[0] if area is not None else None,
        targets_checked=checked, conflicts=conflicts, roads=rows, coverage=coverage,
        buildings_checked=buildings_checked, crossings=crossings,
    )
    return report, sensitivity


def discover_qtsc_sensitivity(
    request: DiscoveryRequest, *, grants: set[tuple[str, str]], objective: Objective,
    corridor_radius_m: float | None = None, root: Path = ROOT,
) -> SensitivityResult:
    """Change only the tree radius. Never silently substitute another objective."""
    if objective == "corridor_gap" and corridor_radius_m is None:
        corridor_radius_m = 10.0
    settings = SensitivitySettings(objective=objective, corridor_radius_m=corridor_radius_m)
    analysis = "cross_layer" if objective == "corridor_gap" else "spatial_gap"
    discovery, area, inputs = _prepare_analysis(request, analysis, grants, root)
    if area is None:
        return SensitivityResult(
            run_id=uuid4(), discovery=discovery, settings=settings, status="blocked",
            limitation="The selection or a required input is unavailable for this objective.",
        )
    corridors = None
    if settings.corridor_radius_m is not None:
        corridors = prepare_corridors(
            area, inputs["pedestrian_routes"], settings.corridor_radius_m, settings.quad_segs,
        )
    scenarios = {}
    for radius in TREE_RADII_M:
        gaps = road_gaps(area, inputs["roads"], inputs["trees"],
                         GapSettings(radius_m=radius, quad_segs=settings.quad_segs))
        if not gaps and not scenarios:
            return SensitivityResult(
                run_id=uuid4(), discovery=discovery, settings=settings, status="no_targets",
                limitation="No road centreline has positive length inside the selection.",
            )
        overlaps = None
        if corridors is not None:
            overlaps, _ = measure_prepared_corridors(gaps, corridors)
        scenarios[radius] = compare_gaps(gaps, overlaps)
    return build_sensitivity(discovery, settings, scenarios)


def discover_qtsc(request: DiscoveryRequest, *, grants: set[tuple[str, str]],
                  root: Path = ROOT) -> DiscoveryResult:
    """Application entry point. Grants must come from a trusted access context."""
    config = load_config(root)
    catalog = discovery_catalog(config, grants=grants, root=root)
    return discover_area(request, config=config, catalog=catalog, root=root)
