"""Evaluate the illustrative horizontal tests independently."""

from geospatial_ai.schemas.canonical import Polygon
from geospatial_ai.schemas.pole import PoleCheck, ProximityEvidence
from geospatial_ai.spatial.proximity import EPSILON_M


def proximity_check(buffer: Polygon, evidence: tuple[ProximityEvidence, ...],
                    radius: float, edge_distance: float) -> PoleCheck:
    closest = evidence[0]
    if closest.relation == "inside":
        status, reason = "fail", "At least one mapped feature falls inside the demo radius."
    elif closest.relation == "touching":
        status, reason = "review", "The nearest mapped feature touches the demo radius."
    elif edge_distance < radius - EPSILON_M:
        status, reason = "review", "Part of the search area extends beyond the site."
    else:
        status, reason = "pass", "No mapped feature is within the demo radius."
    return PoleCheck(status=status, reason=reason, threshold_m=radius,
                     buffer=buffer, evidence=evidence)
