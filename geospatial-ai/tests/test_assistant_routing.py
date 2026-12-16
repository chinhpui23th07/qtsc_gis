"""Independent expectations for the three demo tasks and blocked replies."""

from typing import get_args

import pytest
from pydantic import ValidationError

from geospatial_ai.orchestration.assistant_tools import TOOLS
from geospatial_ai.schemas.assistant import ChatReply, Tool


def test_every_action_has_one_task():
    assert set(TOOLS) == set(get_args(Tool))
    assert {k for k, v in TOOLS.items() if v.task == "discover_insights"} == {
        "scan_gaps", "scan_routes", "parking", "boundary", "explain_rank",
    }
    assert {k for k, v in TOOLS.items() if v.task == "evaluate_proposal"} == {
        "pole", "nearby", "explain_pole",
    }
    assert {k for k, v in TOOLS.items() if v.task == "spatial_optimization"} == {"trees"}


@pytest.mark.parametrize("category,status,action", [
    ("general", "answerable", "pole"), ("gis", "answerable", "none"),
    ("gis", "ready_for_tool", "none"), ("gis", "unsupported", "trees"),
    ("gis", "ambiguous", "parking"), ("gis", "data_gap", "trees"),
    ("gis", "access_denied", "nearby"), ("out_of_scope", "unsupported", "pole"),
])
def test_no_blocked_action(category, status, action):
    with pytest.raises(ValidationError):
        ChatReply(request_id="demo", model="test", category=category, message="Example",
                  task="evaluate_proposal", status=status, action=action)
