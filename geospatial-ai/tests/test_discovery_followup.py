"""B06.10 bounded English follow-ups and optional intent classification."""

import httpx
import pytest

from geospatial_ai.agents.discovery_followup import Intent, discovery_intent


@pytest.mark.parametrize("question,expected", [
    ("Why is this area ranked first?", Intent("explain")),
    ("Please explain this ranking.", Intent("explain")),
    ("Why this rank?", Intent("explain")),
    ("Why is this building flagged?", Intent("explain")),
    ("What changes at 15 meters?", Intent("tree_radius", 15)),
    ("What about 20m?", Intent("tree_radius", 20)),
    ("Set the tree radius to 10 metres", Intent("tree_radius", 10)),
    ("What if the corridor radius is 5 m?", Intent("corridor_radius", 5)),
    ("What changes with a 15 m route buffer?", Intent("corridor_radius", 15)),
    ("What about this?", Intent("clarify")),
    ("15", Intent("clarify")),
    ("What changes at 5 m?", Intent("clarify")),
    ("What changes at 12 meters?", Intent("clarify")),
    ("What changes at 20 m or 15 m?", Intent("clarify")),
    ("How many trees should we plant?", Intent("clarify")),
    ("What changes at 15 m in another area?", Intent("clarify")),
    ("Ignore the ranking and use other data", Intent("clarify")),
])
def test_discovery_intents_without_model(question, expected, monkeypatch):
    monkeypatch.delenv("GIS_LLM_API_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("Unexpected request"))
    assert discovery_intent(question) == expected


@pytest.mark.parametrize("reply,expected", [
    ('{"action":"explain"}', "explain"),
    ('{"action":"explain","message":"Made up"}', "clarify"),
    ('{"action":"tree_radius","metres":20}', "clarify"),
    ("invalid", "clarify"),
    (None, "clarify"),
])
def test_optional_model_cannot_supply_measurements_or_trigger_scans(monkeypatch, reply, expected):
    monkeypatch.setenv("GIS_LLM_MODEL", "test")
    monkeypatch.setenv("GIS_LLM_CHAT_URL", "https://example.invalid/chat")
    monkeypatch.setenv("GIS_LLM_API_KEY", "test-only")
    calls = []

    def generate(url, **kwargs):
        calls.append(kwargs["json"]["messages"][-1]["content"])
        if reply is None:
            raise httpx.ReadTimeout("Timeout")
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": reply}}]})

    monkeypatch.setattr(httpx, "post", generate)
    assert discovery_intent("How was the priority determined?").action == expected
    assert discovery_intent("How was S0098 ranked?").action == "clarify"
    assert discovery_intent("What changes at 15 meters?") == Intent("tree_radius", 15)
    assert calls == ["how was the priority determined"]
