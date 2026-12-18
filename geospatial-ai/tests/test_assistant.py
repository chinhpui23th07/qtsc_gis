"""Exercise /assistant in memory. Never read a developer's key or contact OpenRouter."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from geospatial_ai.agents import assistant
from geospatial_ai.orchestration import assistant as routing
from geospatial_ai.orchestration.assistant_tools import TOOL_PROMPT, TOOLS
from geospatial_ai.api.app import app

QUESTION = {"question": "Check for gaps near walking routes", "request_id": "private-id"}
SUGGESTION = {"message": "I can suggest a scan.", "action": "scan_routes"}
FAKE_KEY = "offline-test-value"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)

    async def blocked(*args, **kwargs):
        pytest.fail("Unexpected provider call")

    monkeypatch.setattr(httpx.AsyncClient, "post", blocked)


def send(**kwargs):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request("POST", "/assistant", json={**QUESTION, **kwargs})

    return asyncio.run(request())


def provider(monkeypatch, suggestion=SUGGESTION, status=200, error=None):
    requests = []

    async def post(client, url, *, headers, json):
        requests.append((url, headers, json))
        if error:
            raise error("unsafe upstream detail")
        return httpx.Response(status, json=data)

    data = {"model": "test/model:free", "choices": [{"message": {"content": json.dumps(suggestion)}}],
            "internal": "unsafe upstream detail"}
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    return requests


def test_energy_history_stays_local(monkeypatch):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    calls = provider(monkeypatch)
    history = [{"question": "Check B137 electricity", "message": "12,500 kWh/day"},
               {"question": "How do I use the map?", "message": "Choose Discover."}]
    assert send(history=history).status_code == 200
    messages = calls[0][2]["messages"]
    assert [m["content"] for m in messages[1:]] == [
        "How do I use the map?", "Choose Discover.", QUESTION["question"]]


def test_cloud_cannot_select_local_energy_action(monkeypatch):
    provider(monkeypatch, {"action": "energy", "message": "Scan."})
    assert send().status_code != 200


def test_assistant_payload(monkeypatch):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    calls = provider(monkeypatch)
    history = [{"question": "Is there a map?", "message": "Yes."}]
    answer = send(history=history)
    assert answer.status_code == 200
    assert answer.json() == {"model": "test/model:free", "request_id": QUESTION["request_id"],
                             "category": "gis", "task": "discover_insights", "status": "ready_for_tool",
                             "message": TOOLS["scan_routes"].message, "action": "scan_routes",
                             "tree_count": None, "energy_view": None}
    [(url, headers, payload)] = calls
    assert url == "https://openrouter.ai/api/v1/chat/completions"
    assert headers == {"Authorization": "Bearer " + FAKE_KEY}
    assert payload["model"] == "openrouter/free"
    assert payload["provider"]["data_collection"] == "deny"
    assert payload["messages"] == [
        {"role": "system", "content": assistant.PROMPT + "\nAvailable map tools:\n" + TOOL_PROMPT},
        {"role": "user", "content": "Is there a map?"},
        {"role": "assistant", "content": "Yes."},
        {"role": "user", "content": QUESTION["question"]},
    ]
    assert QUESTION["request_id"] not in json.dumps(payload)
    assert FAKE_KEY not in json.dumps(payload)


def test_local_key(monkeypatch, tmp_path):
    file = tmp_path / ".env.openrouter"
    file.write_text("OPENROUTER_API_KEY=file-key\n")
    assert assistant.local_key(tmp_path) == FAKE_KEY
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert assistant.local_key(tmp_path) == "file-key"
    file.write_text("INVALID=bad")
    with pytest.raises(assistant.AssistantError, match="not_configured"):
        assistant.local_key(tmp_path)


@pytest.mark.parametrize("payload", [
    {"question": " "}, {"question": "x" * 501}, {"history": [{"question": "Q", "message": "A"}] * 4},
    {"geometry": {}}, {"history": [{"role": "system", "content": "hello"}]},
    {"question": "106.123456, 10.123456"}, {"question": "email me@example.com"},
    {"question": "password=sample"}, {"question": "https://example.com"},
    {"history": [{"question": "Check B123", "message": "OK"}]},
])
def test_invalid_input_stays_local(payload):
    assert send(**payload).status_code == 422


@pytest.mark.parametrize("status, error, code", [
    (401, None, "invalid_key"), (402, None, "quota"), (403, None, "access_denied"),
    (429, None, "rate_limit"), (500, None, "unavailable"),
    (200, httpx.ConnectError, "unreachable"), (200, httpx.ReadTimeout, "timeout"),
])
def test_safe_failure(monkeypatch, status, error, code):
    provider(monkeypatch, status=status, error=error)
    response = send()
    assert response.status_code == {429: 429}.get(status, 504 if error == httpx.ReadTimeout else 503)
    assert response.json() == {"detail": code}


@pytest.mark.parametrize("reply", [
    {**SUGGESTION, "action": "run_sql"}, {**SUGGESTION, "geometry": {}},
    {**SUGGESTION, "message": FAKE_KEY}, {**SUGGESTION, "message": " "},
    {**SUGGESTION, "message": "https://example.org"}, None,
])
def test_invalid_reply(monkeypatch, reply):
    provider(monkeypatch, reply)
    response = send()
    assert response.status_code == 503
    assert response.json() == {"detail": "invalid_answer"}


@pytest.mark.parametrize("question,model_action,category,task,status,action", [
    ("What is GIS?", "general", "general", None, "answerable", "none"),
    ("Write a poem.", "out_of_scope", "out_of_scope", None, "unsupported", "none"),
    ("Predict flooding next year", "scan_routes", "gis", None, "unsupported", "none"),
    ("Can I install a utility pole here?", "pole", "gis", "evaluate_proposal", "needs_input", "pole"),
    ("Why this rank?", "explain_rank", "gis", "discover_insights", "needs_input", "none"),
    ("Can you check whether parking areas overlap buildings?", "parking", "gis", "discover_insights",
     "ready_for_tool", "parking"),
    ("Which streets have tree gaps near walking routes?", "scan_routes", "gis", "discover_insights",
     "ready_for_tool", "scan_routes"),
    ("Which roads have no trees?", "scan_gaps", "gis", "discover_insights", "ready_for_tool", "scan_gaps"),
    ("Show buildings crossing the boundary", "boundary", "gis", "discover_insights", "ready_for_tool", "boundary"),
    ("Locate streets with no trees.", "scan_gaps", "gis", "discover_insights", "ready_for_tool", "scan_gaps"),
    ("What are the buildings crossing the site boundary?", "boundary", "gis", "discover_insights",
     "ready_for_tool", "boundary"),
    ("Where are tree gaps next to walking paths?", "scan_gaps", "gis", None, "ambiguous", "none"),
    ("Where should I plant 5–10 trees?", "trees", "gis", "spatial_optimization", "ambiguous", "none"),
    ("Where can I plant thirty trees for shade?", "trees", "gis", "spatial_optimization", "needs_input", "trees"),
    ("I want to plant 50 trees.", "trees", "gis", None, "ambiguous", "none"),
    ("I want to improve the environment.", "trees", "gis", None, "ambiguous", "none"),
    ("Evaluate my proposed tree sites.", "trees", "gis", "evaluate_proposal", "unsupported", "none"),
    ("How many pedestrians would benefit from the new shade?", "trees", "gis", None, "data_gap", "none"),
    ("Check vertical clearance here", "pole", "gis", "evaluate_proposal", "data_gap", "none"),
    ("Check parking overlaps and find tree gaps", "parking", "gis", None, "ambiguous", "none"),
    ("Can I place a utility pole here?", "trees", "gis", None, "ambiguous", "none"),
    ("Which roads have tree gaps near walking routes?", "scan_gaps", "gis", None, "ambiguous", "none"),
    ("Where can I plant up to 40 trees?", "trees", "gis", "spatial_optimization", "ambiguous", "none"),
    ("Where should I plant trees?", "trees", "gis", "spatial_optimization", "needs_input", "none"),
    ("Find new locations for 20 trees in Central Park", "trees", "gis", "spatial_optimization",
     "unsupported", "none"),
])
def test_routing(monkeypatch, question, model_action, category, task, status, action):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    provider(monkeypatch, {"action": model_action, "message": "Sample model message."})
    result = send(question=question)
    assert result.status_code == 200
    answer = result.json()
    assert (answer["category"], answer["task"], answer["status"], answer["action"]) == (
        category, task, status, action)
    if action == "trees":
        assert answer["tree_count"] == 30
    if category != "general":
        assert answer["message"] != "Sample model message."


@pytest.mark.parametrize("question,expected", [
    ("Find another spot for this utility pole.", "nearby"),
    ("Why did this proposed pole fail?", "explain_pole"),
])
def test_generic_pole_proposal_respects_requested_followup(monkeypatch, question, expected):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    provider(monkeypatch, {"action": "pole", "message": "Check the point."})
    assert send(question=question, has_point=True).json()["action"] == expected
    assert send(question=question).json()["status"] == "needs_input"


@pytest.mark.parametrize("question,proposal", [
    ("Please avoid showing buildings crossing the boundary.", "boundary"),
    ("Please skip the pole check.", "pole"),
    ("Hide roads with no trees.", "scan_gaps"),
    ("Please HIDE parking overlaps.", "parking"),
    ("Don’t check this utility pole.", "pole"),
    ("Show tree gaps excluding pedestrian routes.", "scan_routes"),
])
def test_negated_requests_offer_no_map_action(monkeypatch, question, proposal):
    provider(monkeypatch, {"action": proposal, "message": "Open a map tool."})
    monkeypatch.setattr(routing, "check_inputs", lambda *args: pytest.fail("Unexpected tool check"))
    response = send(question=question, has_point=True)
    assert response.status_code == 200
    answer = response.json()
    assert (answer["status"], answer["action"]) == ("ambiguous", "none")
    assert answer["energy_view"] is None and answer["tree_count"] is None


@pytest.mark.parametrize("condition", ["with no trees", "without trees"])
def test_tree_gap_condition_is_not_an_instruction_to_hide(monkeypatch, condition):
    provider(monkeypatch, {"action": "scan_gaps", "message": "Check gaps."})
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    answer = send(question=f"Show roads {condition}.").json()
    assert (answer["status"], answer["action"]) == ("ready_for_tool", "scan_gaps")


def test_planting_clarification(monkeypatch):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    calls = provider(monkeypatch, {"action": "trees", "message": "Try the planner."})
    question = "I want to plant 50 trees at QTSC to improve the walking experience."
    first = send(question=question).json()
    assert first["status"] == "ambiguous" and first["action"] == "none"
    assert first["model"] == "Local rules"
    prior = [{"question": question, "message": first["message"]}]
    for response, action in [("Find new locations", "trees"), ("Existing tree gaps", "scan_gaps"),
                             ("Evaluate proposed sites", "none")]:
        next_turn = send(question=response, history=prior).json()
        assert next_turn["action"] == action
        assert next_turn["tree_count"] == (50 if action == "trees" else None)
    assert not calls
    assert send(question="Find new locations").json()["action"] == "none"
    assert len(calls) == 1


def test_response_to_quantity_question(monkeypatch):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    provider(monkeypatch, {"action": "trees", "message": "Try the planner."})
    question = "Where can I plant up to 40 trees?"
    first = send(question=question).json()
    history = [{"question": question, "message": first["message"]}]
    assert send(question="25", history=history).json()["tree_count"] == 25


@pytest.mark.parametrize("question,action,selection", [
    ("Find a better spot nearby for this pole", "nearby", "has_point"),
    ("Why this pole location?", "explain_pole", "has_point"),
    ("Why this rank?", "explain_rank", "has_finding"),
])
def test_selection_is_local(monkeypatch, question, action, selection):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: None)
    calls = provider(monkeypatch, {"action": action, "message": "Review the evidence."})
    assert send(question=question).json()["status"] == "needs_input"
    result = send(question=question, **{selection: True}).json()
    assert result["status"] == "ready_for_tool" and result["action"] == action
    assert calls[0][2] == calls[1][2]


@pytest.mark.parametrize("blocker", ["access_denied", "data_gap"])
def test_blocking_inputs(monkeypatch, blocker):
    monkeypatch.setattr(routing, "check_inputs", lambda *args: blocker)
    provider(monkeypatch)
    answer = send().json()
    assert answer["status"] == blocker and answer["action"] == "none"


def test_no_access_or_config_does_not_expose_details(tmp_path):
    assert routing.check_inputs(TOOLS["pole"], tmp_path) == "access_denied"
    assert routing.check_inputs(TOOLS["scan_routes"], tmp_path) == "data_gap"
    configs = tmp_path / "configs"
    configs.mkdir()
    original = Path(__file__).resolve().parents[1] / "configs/qtsc_discovery.json"
    (configs / original.name).write_bytes(original.read_bytes())
    for action in ("scan_routes", "scan_gaps", "boundary", "parking", "trees"):
        assert routing.check_inputs(TOOLS[action], tmp_path) == "access_denied"
