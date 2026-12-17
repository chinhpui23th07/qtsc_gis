"""Run the same point checks for structured input and confirmed pole proposals."""

from collections.abc import Callable, Sequence
from datetime import datetime
from functools import cache
from pathlib import Path
from uuid import uuid4

from shapely import MultiPolygon, Point, Polygon
from shapely.geometry import shape

from geospatial_ai.adapters.qtsc_demo import read_demo_layer
from geospatial_ai.agents.datasets import pole_requirements
from geospatial_ai.rules.pole import proximity_check
from geospatial_ai.schemas.canonical import CanonicalDataSchema
from geospatial_ai.schemas.pole import PoleAssessment, PoleCheck, PolePoint, PoleRules
from geospatial_ai.semantic.catalog import Catalog
from geospatial_ai.spatial.proximity import EPSILON_M, measure

LayerReader = Callable[[str], Sequence[CanonicalDataSchema]]


def evaluate_pole(point: PolePoint, rules: PoleRules, *, snapshot: datetime,
                  read: LayerReader,
                  on_display_edge: Callable[[Polygon | MultiPolygon], bool] | None = None) -> PoleAssessment:
    """Read dependencies lazily. Outside the site, no asset data is requested."""
    origin = Point(point.coordinates)

    def load(role: str) -> Sequence[CanonicalDataSchema]:
        records = read(role)
        types = {"LineString"} if role == "underground_utilities" else {"Polygon", "MultiPolygon"}
        if any(r.entity_type != role or r.crs != point.crs or r.geometry.type not in types
               or r.vertical_datum is not None or r.status == "unknown" for r in records):
            raise ValueError("Incompatible layer for a 2D demo check.")
        if len({r.feature_id for r in records}) != len(records):
            raise ValueError("Duplicate feature IDs in layer.")
        return records

    boundaries = load("boundary")
    boundary = boundaries[0] if len(boundaries) == 1 else None
    site = shape(boundary.geometry.model_dump()) if boundary else None
    if site is None:
        scope = PoleCheck(status="unknown", reason="A unique site boundary is unavailable.")
    elif origin.distance(site.boundary) <= EPSILON_M:
        scope = PoleCheck(status="review", reason="The point lies on the site boundary.")
    elif on_display_edge is not None and on_display_edge(site):
        scope = PoleCheck(status="review", reason="The point lies on the displayed site boundary.")
    elif site.contains(origin):
        scope = PoleCheck(status="pass", reason="The point is inside the site.")
    else:
        scope = PoleCheck(status="fail", reason="The point is outside the site.")

    def check(role: str, radius: float) -> PoleCheck:
        if scope.status != "pass":
            return PoleCheck(status="unknown", threshold_m=radius,
                             reason="Select a point inside the site before measuring.")
        records = load(role)
        if not records:
            return PoleCheck(status="unknown", threshold_m=radius,
                             reason="No compatible layer is available for this check.")
        buffer, evidence = measure(origin, records, radius)
        return proximity_check(buffer, evidence, radius, origin.distance(site.boundary))

    return PoleAssessment(
        run_id=uuid4(), snapshot=snapshot, point=point, rules=rules, boundary=boundary, site=scope,
        utility_2d=check("underground_utilities", rules.utility_radius_m),
        building_2d=check("buildings", rules.building_radius_m),
        clearance_3d=PoleCheck(
            status="unknown",
            reason="The demo lacks verified depths, foundation geometry and a vertical datum.",
        ),
    )


def evaluate_demo_pole(point: PolePoint, rules: PoleRules, *, folder: Path, catalog: Catalog,
                       area: str, crs: str, snapshot: datetime) -> PoleAssessment:
    """Project settings and the access-scoped catalog come from the application."""
    if point.crs != crs:
        raise ValueError("Transform the point to the project CRS before evaluation.")
    read = demo_layer_reader(folder, catalog, area, crs, snapshot)
    return evaluate_pole(point, rules, snapshot=snapshot, read=read)


def demo_layer_reader(folder: Path, catalog: Catalog, area: str, crs: str,
                      snapshot: datetime) -> LayerReader:
    """Keep authorized layer versions in memory for one request only."""
    requests = {r.role: r for r in pole_requirements(area, crs, snapshot, demo=True)}

    @cache
    def read(role: str) -> Sequence[CanonicalDataSchema]:
        match = catalog.query(requests[role])
        if len(match.candidates) != 1:
            return ()
        try:
            return read_demo_layer(folder, match)
        except (OSError, ValueError):
            # Absent or stale artifacts cannot provide evidence of clearance.
            return ()

    return read
