"""Convert selected B02 evidence to GeoJSON without exposing internal file paths."""

from pyproj import Transformer
from shapely import MultiPolygon, Point, Polygon, orient_polygons, transform
from shapely.geometry import mapping, shape

from geospatial_ai.schemas.canonical import CanonicalDataSchema, Geometry
from geospatial_ai.schemas.pole import PoleAssessment

from .contracts import Analysis, Check, Feature, FeatureCollection, MapPoint


def on_map_boundary(site: Polygon | MultiPolygon, point: MapPoint, to_web: Transformer) -> bool:
    """Test contact with the straight WGS84 edges published by this API."""
    # Transform the vertices before testing contact. Projecting an interpolated
    # map point back to metres can move it off the original straight edge.
    edges = transform(site.boundary, to_web.transform, interleaved=False)
    # Only absorb floating-point interpolation noise in longitude/latitude.
    return edges.distance(Point(point.coordinates)) <= 1e-12


def present(result: PoleAssessment, point: MapPoint, area: str, request_id: str | None) -> Analysis:
    to_web = Transformer.from_crs(result.point.crs, "EPSG:4326", always_xy=True)
    features = [Feature(id="proposal", geometry=point.model_dump(), properties={"kind": "proposal"})]
    checks = {}

    def add(check: str, key: str, geometry: Geometry, kind: str, **properties):
        projected = shape(geometry.model_dump())
        web = orient_polygons(transform(projected, to_web.transform, interleaved=False))
        features.append(Feature(
            id=key, geometry=mapping(web),
            properties={"kind": kind, "check": check, **properties},
        ))
        checks[check].feature_ids.append(key)

    def add_source(check: str, feature: CanonicalDataSchema, **properties):
        origin = feature.provenance
        add(check, feature.feature_id, feature.geometry, feature.entity_type,
            dataset_id=origin.dataset_id, dataset_version=origin.dataset_version,
            source_id=origin.source_feature_id, data_status=feature.status.value, **properties)

    for name in ("site", "utility_2d", "building_2d", "clearance_3d"):
        check = getattr(result, name)
        checks[name] = Check(status=check.status, reason=check.reason, threshold_m=check.threshold_m,
                             nearest_m=check.nearest_m, feature_ids=[])
        if name == "site" and result.boundary:
            add_source(name, result.boundary)
        if check.buffer:
            add(name, f"{name}:buffer", check.buffer, "buffer", radius_m=check.threshold_m)
        for item in check.evidence:
            add_source(name, item.feature, distance_m=item.distance_m, relation=item.relation)
            key = item.feature.feature_id
            add(name, f"{name}:measure:{key}", item.measurement, "measurement",
                target_id=key, distance_m=item.distance_m)

    return Analysis(
        request_id=request_id, run_id=result.run_id, snapshot=result.snapshot, area=area,
        measurement_crs=result.point.crs, rule_set_id=result.rules.rule_set_id,
        rule_version=result.rules.version, checks=checks, geojson=FeatureCollection(features=features),
        notice="QTSC demo with illustrative utility lines and thresholds. No installation approval.",
    )
