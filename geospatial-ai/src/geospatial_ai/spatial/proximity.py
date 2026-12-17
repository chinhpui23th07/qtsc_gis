"""Planar distance and drawing geometry. Rule decisions use unrounded distances."""

from collections.abc import Sequence
from math import isclose

from shapely import Point, shortest_line
from shapely.geometry import mapping, shape

from geospatial_ai.schemas.canonical import CanonicalDataSchema, Polygon
from geospatial_ai.schemas.pole import ProximityEvidence

# Numerical tolerance only, independent of survey accuracy and display precision.
EPSILON_M = 1e-8


def measure(
    point: Point, features: Sequence[CanonicalDataSchema], radius: float,
) -> tuple[Polygon, tuple[ProximityEvidence, ...]]:
    """Keep all buffer contacts and all nearest ties, ordered by distance and ID."""
    if not features:
        raise ValueError("Cannot measure an empty layer.")
    distances = []
    for feature in features:
        geometry = shape(feature.geometry.model_dump())
        distances.append((point.distance(geometry), feature.feature_id, feature, geometry))
    distances.sort(key=lambda row: row[:2])
    nearest = distances[0][0]
    evidence = []
    for distance, _, feature, geometry in distances:
        if distance > max(nearest, radius) + EPSILON_M:
            break
        if isclose(distance, radius, abs_tol=EPSILON_M, rel_tol=0):
            relation = "touching"
        else:
            relation = "inside" if distance < radius else "outside"
        # Sub-tolerance endpoints can coincide after the WGS84 round trip.
        witness = point if distance <= EPSILON_M else shortest_line(point, geometry)
        evidence.append(ProximityEvidence(
            feature=feature, distance_m=distance, measurement=mapping(witness), relation=relation,
        ))
    outline = Polygon.model_validate(mapping(point.buffer(radius, quad_segs=32)))
    return outline, tuple(evidence)
