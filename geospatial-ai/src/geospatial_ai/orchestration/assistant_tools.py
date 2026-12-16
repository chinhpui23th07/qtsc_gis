"""Allowlist shared by the provider prompt, local policy and data checks."""

from dataclasses import dataclass
from typing import Literal

from geospatial_ai.agents.intent import DISCOVER, EVALUATE, OPTIMIZE
from geospatial_ai.schemas.assistant import Tool
from geospatial_ai.schemas.geo_intent import Task


@dataclass(frozen=True)
class MapTool:
    task: Task
    purpose: str
    message: str
    group: str | None = None
    selection: Literal["point", "finding"] | None = None


TOOLS: dict[Tool, MapTool] = {
    "scan_routes": MapTool(DISCOVER, "tree proximity gaps near sample walking routes",
                           "Scan QTSC for gaps near sample walking routes using 10 m radii.", "cross_layer"),
    "scan_gaps": MapTool(DISCOVER, "existing road segments far from mapped trees",
                         "Scan QTSC for road sections more than 10 m from mapped trees. "
                         "This measures proximity, not shade.", "spatial_gap"),
    "parking": MapTool(DISCOVER, "existing parking overlaps with buildings",
                       "Scan QTSC for overlaps between parking areas and buildings.", "spatial_conflict"),
    "boundary": MapTool(DISCOVER, "buildings crossing the site boundary",
                        "Scan for buildings crossing the QTSC boundary.", "spatial_anomaly"),
    "explain_rank": MapTool(DISCOVER, "explain the rank of a selected discovery finding",
                            "Review the evidence behind the selected rank.", selection="finding"),
    "pole": MapTool(EVALUATE, "check one proposed utility pole at a map point",
                    "Open the utility pole tool to check the proposed point.", selection="point"),
    "nearby": MapTool(EVALUATE, "find an alternative for a selected utility pole",
                      "Look for an alternative near the selected pole location.", selection="point"),
    "explain_pole": MapTool(EVALUATE, "explain a selected pole check",
                            "Review the evidence for the selected point.", selection="point"),
    "trees": MapTool(OPTIMIZE, "find NEW tree locations to maximize additional sidewalk shade",
                     "Review the number of new trees, sidewalk shade goal and time in Trees before comparing plans."),
}

TOOL_PROMPT = "\n".join(f"{name} = {tool.purpose}" for name, tool in TOOLS.items())
