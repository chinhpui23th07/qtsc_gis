"""Budget, leakage and diagnostic checks. Never contact a model in this suite."""

import asyncio
import csv
import json

import pytest

from evaluation.benchmarks.routing import Label, export_review, read_bank, reviewed
from evaluation.metrics.routing import score
from experiments import routing_eval as run
from geospatial_ai.orchestration import assistant as router
from geospatial_ai.orchestration.assistant_tools import TOOLS


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    async def offline(*args):
        pytest.fail("Unexpected provider call")

    monkeypatch.setattr(run.cloud, "propose", offline)
    monkeypatch.setattr(router, "check_inputs", lambda tool, root: None if root == run.ROOT else "access_denied")


def evaluate(cases, session):
    return asyncio.run(run.evaluate(cases, session))


def test_bank_and_input_isolation():
    cases = read_bank()
    assert len(cases) == 40
    assert {c.expected.action for c in cases} == set(TOOLS) | {"none"}
    assert len({c.expected.status for c in cases}) == 7
    for case in cases:
        assert case.request().request_id == "evaluation"
        assert set(case.request().model_dump()) == {"question", "history", "has_point", "has_finding", "request_id"}
    a, b = cases[:2]
    assert a.model_copy(update={"expected": b.expected, "id": "99"}).request() == a.request()


def test_baseline_and_empty_cache_stay_offline(tmp_path):
    cases = read_bank()
    report = evaluate(cases, run.Proposals("baseline", 0, tmp_path))
    assert not report["errors"] and report["attempts"] == 0 and len(report["rows"]) == len(cases)
    assert next(row for row in report["rows"] if row["id"] == "38")["prediction"]["action"] == "scan_gaps"
    replay = evaluate(cases, run.Proposals("replay", 0, tmp_path))
    assert replay["local_only"] == ["07", "31", "32", "33", "34"]
    assert replay["provider_routes"]["exact"]["rate"] is None
    assert len(replay["skipped"]) == 35
    assert not list(tmp_path.iterdir())


def test_bounded_attempts_minimal_cache_and_replay(tmp_path, monkeypatch):
    seen = []

    async def propose(body, root, tools):
        seen.append(body.question)
        return run.cloud.Suggestion(action="scan_gaps", message="Do not persist this text."), "demo/free"

    monkeypatch.setattr(run.cloud, "propose", propose)
    cases = read_bank()[:3]
    live = evaluate(cases, run.Proposals("live", 1, tmp_path))
    assert live["attempts"] == 1 and live["skipped"] == ["02", "03"]
    assert seen == [cases[0].question]
    saved, = tmp_path.iterdir()
    assert set(json.loads(saved.read_text())) == {"key", "action", "model", "elapsed_ms"}
    assert "persist" not in saved.read_text() and seen[0] not in saved.read_text()
    replay = evaluate(cases, run.Proposals("replay", 0, tmp_path))
    assert replay["attempts"] == 0 and replay["cache_hits"] == 1
    assert live["provider_routes"] == replay["provider_routes"]
    again = evaluate(cases, run.Proposals("live", 1, tmp_path))
    assert again["attempts"] == 1 and again["cache_hits"] == 1
    assert seen == [c.question for c in cases[:2]]
    monkeypatch.setattr(run.cloud, "PROMPT", "Updated provider prompt")
    assert evaluate(cases, run.Proposals("replay", 0, tmp_path))["cache_hits"] == 0


@pytest.mark.parametrize("error", ["rate_limit", "timeout", "quota", "invalid_answer", "invalid_key"])
def test_stop_after_first_failure(tmp_path, monkeypatch, error):
    async def fail(*args):
        raise run.cloud.AssistantError(error)

    monkeypatch.setattr(run.cloud, "propose", fail)
    result = evaluate(read_bank()[:7], run.Proposals("live", 3, tmp_path))
    assert result["attempts"] == 1
    assert result["errors"][0]["code"] == error
    assert result["local_only"] == ["07"]
    assert len(result["skipped"]) == 5 and not list(tmp_path.iterdir())
    assert result["provider_routes"]["coverage"]["hits"] == 0


@pytest.mark.parametrize("budget", [-1, 4, 50])
def test_budget_rejects_unbounded_runs(tmp_path, budget):
    with pytest.raises(ValueError):
        run.Proposals("live", budget, tmp_path)


def test_metric_denominators_and_wrong_actions():
    a, b, _, d = read_bank()[:4]
    metrics = score([a, b, d], {a.id: b.expected, b.id: b.expected, d.id: a.expected})
    assert metrics["category"]["hits"] == 2
    assert metrics["tool"] == {"hits": 1, "total": 2, "rate": 0.5}
    assert metrics["unwanted_tool"]["rate"] == 1
    assert metrics["clarification"]["precision"]["rate"] == 0.5
    assert metrics["clarification"]["recall"]["rate"] == 1
    assert metrics["clarification"]["f1"] == 0.6667
    assert metrics["exact"]["hits"] == 1
    assert metrics["action_confusions"] == {"scan_gaps -> pole": 1, "none -> scan_gaps": 1}
    assert score([a, b], {a.id: a.expected})["coverage"]["rate"] == 0.5
    with pytest.raises(ValueError):
        score([a], {"unknown": a.expected})


@pytest.mark.parametrize("with_energy", [False, True])
def test_blind_review_validation(tmp_path, with_energy):
    cases = read_bank(with_energy=True) if with_energy else read_bank()[:3]
    sheet = tmp_path / "review.csv"
    export_review(cases, sheet)
    with pytest.raises(FileExistsError):
        export_review(cases, sheet)
    with pytest.raises(ValueError):
        reviewed(cases, sheet)
    with sheet.open() as source:
        rows = list(csv.DictReader(source))
    assert all(not row[k] for k in Label.model_fields for row in rows)
    assert all("local_only" not in row for row in rows)
    assert all("id" not in row for row in rows)
    by_token = {c.token(): c for c in cases}
    for row in rows:
        row.update(by_token[row["token"]].expected.model_dump(), reviewed_by="fixture",
                   reviewed_on="2026-12-16", evidence_ref="unit-test")

    def write(items):
        with sheet.open("w", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(items)

    write(rows)
    assert reviewed(cases, sheet) == cases
    for bad in (rows[:-1], rows + rows[:1], [dict(rows[0], question="Modified"), *rows[1:]]):
        write(bad)
        with pytest.raises(ValueError):
            reviewed(cases, sheet)


def test_energy_extension_keeps_original_cases_and_provider_private(tmp_path):
    cases = read_bank(with_energy=True)
    assert len(cases) == 72 and cases[:40] == read_bank()
    assert all(c.local_only for c in cases[40:])
    assert all(not (set(c.request().model_dump()) & set(Label.model_fields)) for c in cases)
    # Simulate a regression where a local-only question goes down the provider path.
    wrong = cases[40].model_copy(update={"question": "Show gaps along walking routes."})
    report = evaluate([wrong], run.Proposals("live", 3, tmp_path))
    assert report["errors"][0]["code"] == "unexpected_provider"
    assert report["attempts"] == 0 and not list(tmp_path.iterdir())
    assert report["energy_routes"]["coverage"]["hits"] == 0
    assert report["provider_routes"]["coverage"]["total"] == 0


@pytest.mark.parametrize("key,wrong", [("metric", "co2"), ("level", "normal"), ("top", 3)])
def test_right_action_wrong_energy_filter(key, wrong):
    case = read_bank(with_energy=True)[40]
    prediction = Label(**{**case.expected.model_dump(), key: wrong})
    metrics = score([case], {case.id: prediction})
    assert metrics["tool"]["hits"] == 1
    assert metrics["energy_view"]["hits"] == metrics["exact"]["hits"] == 0
    assert metrics["by_status"]["ready_for_tool"]["hits"] == 0
    assert list(metrics["mismatches"][0]["differences"]) == [key]


def test_review_rejects_partial_or_incompatible_view():
    label = read_bank(with_energy=True)[40].expected.model_dump()
    for change in ({"metric": None}, {"level": None}, {"building_id": "B123"}, {"top": 101},
                   {"action": "none"}, {"task": "evaluate_proposal"}, {"tree_count": 5}):
        with pytest.raises(ValueError):
            Label(**{**label, **change})


@pytest.mark.parametrize("question,action,model_action,status", [
    ("Could we install a power pole here?", "pole", "clarify", "needs_input"),
    ("Can we put a utility pole here?", "pole", "none", "needs_input"),
    ("Move a pole somewhere", "none", "clarify", "ambiguous"),
    ("Check the pole and building plans", "none", "clarify", "ambiguous"),
    ("Find treeless streets", "scan_gaps", "scan_gaps", "ready_for_tool"),
    ("Show treeless courtyards", "none", "scan_gaps", "ambiguous"),
])
def test_router_checks_the_specific_proposal(question, action, model_action, status):
    async def proposer(*args):
        return run.cloud.Suggestion(action=model_action, message="Check the request."), "test"

    request = run.ChatRequest(request_id="test", question=question)
    result = asyncio.run(router.suggest(request, run.ROOT, provider=proposer))
    assert (result.action, result.status) == (action, status)
