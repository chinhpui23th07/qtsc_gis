"""Render only facts from the freshly evaluated point."""

from geospatial_ai.agents.pole_followup import Focus
from geospatial_ai.schemas.pole import PoleAssessment


def explain(result: PoleAssessment, focus: Focus = "overview") -> str:
    if focus == "clearance_3d":
        return result.clearance_3d.reason
    if focus == "site" or result.site.status != "pass":
        return result.site.reason
    sentences = []
    for key, label in (("utility_2d", "Utility line"), ("building_2d", "Building")):
        if focus not in ("overview", key):
            continue
        check = getattr(result, key)
        if not check.evidence:
            sentences.append(f"{label} data is unavailable for this check.")
            continue
        nearest = check.evidence[0]
        identifier = nearest.feature.feature_id.split(":")[-1]
        distance = nearest.distance_m
        shown = f"{distance:.3f} m"
        if distance and check.status != "review" and round(distance, 3) == check.threshold_m:
            shown = f"{distance:.9f} m"
        if 0 < distance < 0.001:
            shown = "less than 0.001 m"
        if check.status == "review":
            reason = check.reason
        elif check.status == "fail":
            reason = "This falls inside the demo radius."
        else:
            reason = "This exceeds the demo radius."
        sentences.append(f"{label} {identifier} is {shown} away "
                         f"(radius {check.threshold_m:g} m). {reason}")
    sentences.append(result.clearance_3d.reason)
    return " ".join(sentences)
