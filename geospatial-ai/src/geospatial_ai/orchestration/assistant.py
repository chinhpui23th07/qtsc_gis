"""Route local daily lookups and combine T23 with model suggestions for other tools."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from geospatial_ai.agents.assistant import Suggestion, propose, validate_chat
from geospatial_ai.agents.english import EXCLUDED_ACTION, tree_count_range
from geospatial_ai.agents.intent import DISCOVER, EVALUATE, OPTIMIZE, QUESTIONS, parse_intent
from geospatial_ai.agents.pole_request import pole_request
from geospatial_ai.schemas.assistant import Category, ChatReply, ChatRequest, Status, Tool
from geospatial_ai.schemas.geo_intent import Task

from .assistant_inputs import check_inputs
from .assistant_tools import TOOL_PROMPT, TOOLS
from .energy_assistant import energy_question, local_answer, public_context

TREE_CHOICE = ("Do you want to find new planting locations, evaluate proposed sites, "
               "or discover existing tree gaps?")
TREE_COUNT = "How many new trees should I plan for? Give one exact number."
SCOPE = ("I can help with GIS concepts, tree gaps, parking overlaps, boundaries, utility poles, "
         "tree planning and daily electricity or grid CO₂ rankings.")
UNSUPPORTED = "This demo has no tool for that analysis. " + SCOPE


def _context(body: ChatRequest) -> tuple[str, Tool | None]:
    """Only bind a short, explicit answer to the immediately preceding clarification."""
    if not body.history:
        return body.question, None
    previous = body.history[-1].question
    answer = body.question.strip(" .?!").casefold()
    if body.history[-1].message == TREE_COUNT and re.fullmatch(r"[1-9]\d{0,3}(?: trees?)?", answer):
        return f"Find new locations for {answer.split()[0]} trees.", "trees"
    if body.history[-1].message != TREE_CHOICE:
        return body.question, None
    if re.fullmatch(r"(?:find |choose |look for )?new (?:planting |tree )?(?:locations|sites|spots)", answer):
        return previous + " Find new locations.", "trees"
    if re.fullmatch(r"(?:discover |find |show )?(?:existing )?tree gaps", answer):
        return body.question, "scan_gaps"
    if re.fullmatch(r"(?:evaluate |check )?(?:existing|proposed) (?:locations|sites|spots)", answer):
        return "Evaluate proposed tree sites.", "trees"
    return body.question, None


Proposer = Callable[[ChatRequest, Path, str], Awaitable[tuple[Suggestion, str]]]


async def suggest(body: ChatRequest, root: Path, *, provider: Proposer | None = None) -> ChatReply:
    if energy_question(body.question):
        return await local_answer(body, root)
    body = public_context(body)
    validate_chat(body)
    question, confirmed = _context(body)
    text = " ".join(question.casefold().split())
    model = "Local rules"
    try:
        intent = parse_intent(question, places=("QTSC",))
    except ValueError:
        return ChatReply(request_id=body.request_id, model=model, category="gis", status="ambiguous",
                         message="Please restate one goal with consistent quantities and timing.")
    stated = intent.stated

    def reply(status: Status, message: str, task: Task | None = None, tool: Tool | None = None,
              *, category: Category = "gis", count: int | None = None) -> ChatReply:
        return ChatReply(request_id=body.request_id, model=model, category=category, status=status,
                         task=task, action=tool or "none", message=message, tree_count=count)

    def has(pattern: str) -> bool:
        return bool(re.search(r"\b(?:" + pattern + r")\b", text))

    # A known missing task or explicit answer needs no cloud round trip.
    planting = has(r"trees?") and (has(r"plant|planting|add|place|allocate")
                                    or has(r"locate") and not has(r"no trees|tree gaps?|without trees|missing trees"))
    if confirmed:
        action = confirmed
    elif (planting and intent.task is None
          and re.match(r"(?:(?:i|we) (?:want|would like|plan) to |please )?plant ", text)
          and not has(r"new (?:planting )?(?:locations|sites)|person[- ]minutes|pedestrians|how many")):
        return reply("ambiguous", TREE_CHOICE)
    else:
        proposed, model = await (provider or propose)(body, root, TOOL_PROMPT)
        action = proposed.action

    if action == "out_of_scope" or has(r"translate|(?:write|compose) (?:me )?(?:a )?(?:poem|song|story)"):
        return reply("unsupported", SCOPE, category="out_of_scope")
    definition = bool(re.match(r"(?:what (?:is|are|does)|define|explain the concept of) ", text))
    site_query = has(r"buildings? (?:that |which )?(?:cross\w*|outside)") and has(r"boundary|perimeter")
    if definition and not site_query and not has(r"here|selected|this|how many|which|qtsc|our|best|current|my|nearby"):
        if action == "general":
            return reply("answerable", proposed.message, category="general")
        return reply("ambiguous", "Do you want a definition or a map analysis?")

    # Known limits of this demo are independent of the model's suggested action.
    if has(r"flood(?:s|ing)?|traffic forecast|ev chargers?|charging stations?"):
        return reply("unsupported", UNSUPPORTED, intent.task)
    if has(r"person[- ]minutes|pedestrian counts?|how many (?:people|pedestrians|walkers)") and has(
        r"shade|shaded|trees?|walking|sidewalks?|person[- ]minutes"
    ):
        return reply("data_gap", "Pedestrian counts by segment and time are missing. "
                     "I can help plan for shaded sidewalk area instead.", OPTIMIZE if has(r"plant|planting") else intent.task)
    if has(r"3d clearance|vertical clearance"):
        return reply("data_gap", "The demo cannot verify vertical clearance from its 2D measurements.", EVALUATE)

    tree_proposal = has(r"trees?") and has(r"evaluate|assess|check|review") and has(
        r"proposed|proposal|planned|planting sites|existing locations")
    gaps = has(r"tree gaps?|lack trees|missing trees|without trees|no trees|far from trees|gaps near")
    if has(r"treeless") and has(r"roads?|streets?|roadways?"):
        gaps = True
    pole = has(r"(?:utility |power |electricity )?poles?")
    parking = has(r"parking|car parks?") and has(r"overlaps?|overlapping|intersect|conflicts?")
    boundary = has(r"boundary|boundaries") and has(r"buildings?|crossings?")
    discovery = gaps or parking or boundary
    if sum((discovery, pole, planting or tree_proposal)) > 1 or sum((gaps, parking, boundary)) > 1:
        return reply("ambiguous", "Which check should we do first? Please ask for one map operation at a time.")
    if tree_proposal:
        return reply("unsupported", "I can plan new tree locations, but cannot evaluate a supplied tree layout.", EVALUATE)
    if EXCLUDED_ACTION.search(text):
        return reply("ambiguous", "Which single map operation would you like me to suggest?")
    if planting and intent.task is None and not confirmed and not has(r"new (?:planting )?(?:locations|sites)"):
        return reply("ambiguous", TREE_CHOICE)
    if action in {"clarify", "none"}:
        # A single supported pole check may need a point, not a choice of task.
        if parking and has(r"buildings?"):
            action = "parking"
        elif pole and pole_request(question, "QTSC") == "evaluate":
            action = "pole"
        else:
            return reply("ambiguous", TREE_CHOICE if planting else QUESTIONS["task"])
    if action == "unsupported":
        return reply("unsupported", UNSUPPORTED, intent.task)
    if action == "general":
        if discovery or planting or has(r"selected|here|how many|which|this point|my site"):
            return reply("ambiguous", QUESTIONS["task"])
        return reply("answerable", proposed.message, category="general")

    # A generic point check would discard an explicit follow-up request.
    if action == "pole" and pole:
        alternative = has(r"alternative|(?:better|another) (?:spot|location|point)")
        explanation = has(r"why|explain|reason|evidence")
        if alternative and explanation:
            return reply("ambiguous", "Should I explain this pole check or find an alternative?", EVALUATE)
        if alternative:
            action = "nearby"
        elif explanation:
            action = "explain_pole"
    tool = TOOLS[action]
    if stated.scope and stated.scope.casefold() != "qtsc":
        return reply("unsupported", "The current map tools cover QTSC only.", tool.task)
    # T23's task is a broad hint. For example, 'check' also occurs in discovery requests.
    expected = DISCOVER if discovery else EVALUATE if pole else OPTIMIZE if planting else None
    cues = {
        "scan_gaps": gaps or has(r"trees?|canopy"),
        "scan_routes": has(r"walking|pedestrian|routes?|corridors?"),
        "parking": has(r"parking|car parks?"),
        "boundary": has(r"boundar(?:y|ies)|perimeter|outside|crossings?"),
        "trees": has(r"trees?|planting"),
        "pole": pole or body.has_point,
        "nearby": has(r"nearby|alternative|better (?:spot|location|point)|another (?:spot|location|point)"),
        "explain_pole": has(r"why|explain|reason|evidence") and (pole or body.has_point),
        "explain_rank": has(r"rank(?:ing|ed)?|finding|first") or body.has_finding,
    }
    if (not cues[action] or expected and expected != tool.task or parking and action != "parking"
            or boundary and action != "boundary" or gaps and action not in {"scan_routes", "scan_gaps"}
            or gaps and has(r"(?:walking|pedestrian) (?:routes?|paths?|corridors?|trails?)") and action != "scan_routes"
            or action == "trees" and intent.task == EVALUATE and not confirmed
            or not expected and intent.task and intent.task != tool.task and not tool.selection):
        return reply("ambiguous", TREE_CHOICE if planting else QUESTIONS["task"])
    if pole and stated.quantity and stated.quantity.value > 1:
        return reply("unsupported", "The pole tool checks one proposed point at a time.", EVALUATE)
    if tool.selection == "finding" and not body.has_finding:
        return reply("needs_input", "Select a finding in Discover first, then ask why it ranked there.", tool.task)
    if action == "trees" and (has(r"up to|at most|at least|between|or|versus|zero|0 trees?")
                              or tree_count_range(text)):
        return reply("ambiguous", TREE_COUNT, OPTIMIZE)

    blocker = await asyncio.to_thread(check_inputs, tool, root)
    if blocker == "access_denied":
        return reply(blocker, "Local access to the required inputs could not be verified.", tool.task)
    if blocker:
        return reply(blocker, "Required inputs could not be verified in the local catalog.", tool.task)
    if tool.selection == "point" and not body.has_point:
        return reply("needs_input", "Select a proposed point in Utility pole first.", tool.task, "pole")
    if action == "trees":
        if (not stated.quantity or stated.quantity.value > 9999
                or (stated.entity or "").casefold() not in {"tree", "trees", "tree planting sites"}):
            return reply("needs_input", TREE_COUNT, OPTIMIZE)
        return reply("needs_input", tool.message, tool.task, action, count=stated.quantity.value)
    return reply("ready_for_tool", tool.message, tool.task, action)
