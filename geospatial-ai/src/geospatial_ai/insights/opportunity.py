"""Suggest survey sections without inferring planting sites, traffic or shade."""

from geospatial_ai.schemas.insight import InsightList
from geospatial_ai.schemas.opportunity import SurveyPlan
from geospatial_ai.schemas.sensitivity import Objective


def survey_plan(report: InsightList, objective: Objective) -> SurveyPlan | None:
    """Use the selected measurement only. Preserve all first-place ties."""
    group = next((g for g in report.groups if g.criterion == objective), None)
    if (report.discovery.area is None or group is None or group.status != "evaluated"
            or not group.items):
        return None

    checks = (
        "Check mapped trees and canopy extent along the highlighted sections.",
        "Record sidewalk boundaries, available planting space and utility constraints.",
    )
    reason = "Largest total length outside mapped tree buffers in this area."
    if objective == "corridor_gap":
        reason = "Largest length outside mapped tree buffers within the selected walking corridors."
        checks += ("Verify walking routes and count pedestrians by time of day. Demo routes have limited coverage.",)

    return SurveyPlan(
        objective=objective,
        evidence_ids=tuple(item.evidence.evidence_id for item in group.items if item.rank == 1),
        reason=reason, field_checks=checks,
        required_inputs={
            "evaluate_proposal": ("planting_constraints", "proposed_location"),
            "spatial_optimization": ("planting_constraints", "candidate_sites", "budget"),
        },
    )
