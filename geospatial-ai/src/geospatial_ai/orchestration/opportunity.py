"""Pass verified survey evidence only to a compatible application-owned tree tool."""

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from geospatial_ai.insights.opportunity import survey_plan
from geospatial_ai.schemas.insight import InsightList
from geospatial_ai.schemas.opportunity import Destination, Requirement, SurveyContext
from geospatial_ai.schemas.sensitivity import Objective


class TreePlanningTool(Protocol):
    """The receiver checks current inputs for this scope before opening a draft."""

    def verified_inputs(self, context: SurveyContext) -> set[Requirement]: ...

    def open_draft(self, context: SurveyContext) -> None: ...


def transfer_survey(
    report: InsightList, evidence_id: UUID, *, objective: Objective, destination: Destination,
    grants: set[tuple[str, str]], tools: Mapping[tuple[Destination, Objective], TreePlanningTool],
) -> None:
    """Use an authorized server report. Never accept client-supplied geometry or readiness."""
    item = report.resolve(evidence_id, grants=grants)
    plan = survey_plan(report, objective)
    area = report.discovery.area
    if plan is None or area is None or evidence_id not in plan.evidence_ids:
        raise ValueError("Choose a survey priority for this objective.")
    tool = tools.get((destination, objective))
    if tool is None or destination not in plan.required_inputs:
        raise LookupError("No compatible tree planning tool is available.")

    context = SurveyContext(
        project=report.discovery.project, snapshot=report.discovery.snapshot, area=area,
        settings=report.settings, objective=objective, finding=item,
    )
    verified = tool.verified_inputs(context)
    missing = [key for key in plan.required_inputs[destination] if key not in verified]
    if missing:
        raise ValueError("Missing required inputs: " + ", ".join(missing))
    tool.open_draft(context)
