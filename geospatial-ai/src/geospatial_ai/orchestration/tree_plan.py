"""B07.1 turns a tree request into a confirmed goal and a metadata-only check."""

import re
from collections.abc import Callable
from zoneinfo import ZoneInfo

from geospatial_ai.agents.datasets import requirements_for_goal
from geospatial_ai.agents.english import NUMBER, tree_count_range
from geospatial_ai.agents.goals import (
    WALKING, answer_goal, decompose_goal, goal_question, parse_goal_period,
)
from geospatial_ai.agents.intent import OPTIMIZE, parse_intent
from geospatial_ai.schemas.dataset import DatasetRequirementSchema
from geospatial_ai.schemas.geo_intent import Clarification
from geospatial_ai.schemas.goal import GoalDecomposition
from geospatial_ai.schemas.tree_plan import ShadeInput, TreeAnswer, TreePlan, TreeRequest
from geospatial_ai.semantic.catalog import Catalog


TREE_ENTITIES = {"tree", "trees", "tree planting site", "tree planting sites"}


class InvalidTreeAnswer(ValueError):
    """The client must correct the current answer before appending another turn."""


def _confirm_local_time(goal: GoalDecomposition) -> GoalDecomposition:
    """A matching date inside a longer, ambiguous time expression needs confirmation."""
    intent = goal.intent
    quote = intent.stated.time_window
    if not goal.selected or not quote or any(c.field == "time_window" for c in intent.clarifications):
        return goal
    rest = intent.utterance.replace(quote, "", 1)
    if not re.search(
        r"\b(?:noon|midnight|\d{1,2}:\d{2}|\d{1,2} ?[ap]m|UTC|GMT|PST|EST|Z)\b|[+-]\d{2}:\d{2}",
        rest, re.I,
    ):
        return goal
    pending = [*intent.clarifications, Clarification(field="time_window", reason="ambiguous")]
    return goal.model_copy(update={"intent": intent.model_copy(update={"clarifications": pending})})


def _prepare(question: str, project: str) -> GoalDecomposition:
    goal = decompose_goal(parse_intent(question, places=(project,)))
    intent = goal.intent
    stated = intent.stated
    if (stated.entity or "").casefold() not in TREE_ENTITIES:
        return goal

    pending = {item.field: item for item in intent.clarifications}
    if not stated.scope:
        pending.setdefault("scope", Clarification(field="scope", reason="missing"))
    elif re.search(rf"\b{re.escape(project)} (?:and|or) [A-Z]{{2,}}\b", question):
        pending["scope"] = Clarification(field="scope", reason="ambiguous")
    if tree_count_range(question):
        # The last count in a range is not a confirmed planting quantity.
        intent = intent.model_copy(update={"stated": stated.model_copy(update={"quantity": None})})
        pending["quantity"] = Clarification(field="quantity", reason="ambiguous")
    elif not stated.quantity:
        pending.setdefault("quantity", Clarification(field="quantity", reason="missing"))
    if not goal.options and not stated.goal and not stated.metric:
        # Offer both measures even for a bare request to find planting sites.
        goal = goal.model_copy(update={"options": WALKING})
        pending.setdefault("metric", Clarification(field="metric", reason="missing"))
    order = ("task", "scope", "quantity", "constraints", "priorities", "metric", "time_window")
    questions = [pending.pop(field) for field in order if field in pending]
    intent = intent.model_copy(update={"clarifications": questions + list(pending.values())})
    return _confirm_local_time(goal.model_copy(update={"intent": intent}))


def _unsupported(goal: GoalDecomposition, project: str) -> str | None:
    intent = goal.intent
    if intent.task and intent.task != OPTIMIZE:
        return "This planner finds new tree locations. Existing proposals need a separate evaluation."
    if intent.stated.scope and intent.stated.scope.casefold() != project.casefold():
        return f"This demo supports tree planning at {project} only."
    if (intent.stated.entity or "").casefold() not in TREE_ENTITIES:
        return "Ask about finding new tree planting locations."
    if re.search(r"\b(?:do not|don't|never|avoid) (?:plant|planting|add|adding)\b", intent.utterance, re.I):
        return "Confirm a positive request for new tree planting locations."
    if re.search(r"\b(?:minimi[sz]e|reduce|decrease) (?:the )?shaded\b", intent.utterance, re.I):
        return "This planner supports increasing shade only."
    if goal.options != WALKING:
        return "This demo supports shaded sidewalk area and shaded person-minutes."
    return None


def _answer(goal: GoalDecomposition, turn: TreeAnswer) -> GoalDecomposition:
    pending = goal.intent.clarifications
    if not pending or pending[0].field != turn.field:
        raise InvalidTreeAnswer("Answer only the current question in the order shown.")
    answer = turn.answer
    if turn.field == "quantity":
        match = re.fullmatch(rf"({NUMBER})(?: trees?)?", answer, re.I)
        if not match:
            raise InvalidTreeAnswer("Specify one positive whole number of trees.")
        answer = match[1]
    if turn.field == "time_window" and goal.selected:
        period = parse_goal_period(answer, goal.selected.time_basis)
        if not period or period[0] != answer.rstrip("."):
            raise InvalidTreeAnswer("Provide one local date and time or one same-day interval.")
    try:
        updated = answer_goal(goal, turn.field, answer)
        if turn.field in ("metric", "priorities"):
            return _confirm_local_time(updated)
        return updated
    except ValueError as exc:
        raise InvalidTreeAnswer("Provide one valid answer to the current question.") from exc


def _check(catalog: Catalog, need: DatasetRequirementSchema) -> ShadeInput:
    candidates = catalog.query(need).candidates
    if len(candidates) != 1:
        return ShadeInput(requirement=need, status="ambiguous" if candidates else "unavailable")
    source, = candidates
    return ShadeInput(
        requirement=need, status="matched", dataset_id=source.dataset_id,
        dataset_version=source.dataset_version, data_status=source.status,
    )


def plan_trees(request: TreeRequest, *, project: str, crs: str, timezone: ZoneInfo,
               get_catalog: Callable[[], Catalog]) -> TreePlan:
    """Replay explicit answers, then check visible metadata. Never execute placement here."""
    goal = _prepare(request.question, project)
    for turn in request.answers:
        if _unsupported(goal, project):
            raise InvalidTreeAnswer("Start a new request for a supported tree planning goal.")
        goal = _answer(goal, turn)

    common = dict(request_id=request.request_id, goal=goal, timezone=timezone.key)
    if reason := _unsupported(goal, project):
        return TreePlan(**common, status="unsupported", message=reason)
    if question := goal_question(goal):
        field = goal.intent.clarifications[0].field
        if field == "quantity":
            question = "How many trees should I plan for? Give one positive whole number."
        elif field == "scope":
            question = f"Which site should I use? This demo covers {project}."
        return TreePlan(**common, status="needs_input", field=field, message=question)

    needs = requirements_for_goal(goal, crs=crs, timezone=timezone, demo=True)
    catalog = get_catalog()
    # Preserve the original scope quote but query the canonical catalog area.
    checks = tuple(_check(catalog, need.model_copy(update={"area": project})) for need in needs)
    missing = [entry.requirement.role for entry in checks if entry.status != "matched"]
    if missing:
        message = "Some required shade inputs are missing or ambiguous. Check the input list."
        if "pedestrian_occupancy" in missing:
            message = ("Shaded person-minutes require pedestrian counts by sidewalk segment and interval. "
                       "Walking routes alone cannot provide these counts.")
        return TreePlan(**common, status="data_gap", message=message, shade_inputs=checks)
    notice = "This demo uses simulated inputs. " if any(e.data_status == "simulated" for e in checks) else ""
    return TreePlan(
        **common, status="metadata_matched", shade_inputs=checks,
        message=notice + "Shade metadata matched. Planting constraints and candidate sites still need verification.",
    )
