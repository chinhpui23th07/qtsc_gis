"""Bounded, per-application context for the local single-user demo."""

from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field

from geospatial_ai.adapters.qtsc_discovery import discovery_catalog, load_config
from geospatial_ai.agents.discovery_followup import discovery_intent
from geospatial_ai.insights.discovery_followup import explain_change, explain_ranking, ranked_group
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.insight import InsightList

from .discovery import ScanRequest, ScanResponse, evaluate_scan, read_grants

MAX_SCANS = 8
LIFETIME_SECONDS = 900
STALE = "This scan is unavailable or its access has changed. Scan again."


class AreaQuestion(Contract):
    request_id: Text = Field(max_length=100)
    run_id: UUID
    evidence_id: UUID | None = None
    question: Text = Field(max_length=300)


class AreaAnswer(Contract):
    request_id: str
    run_id: UUID
    evidence_id: UUID | None
    status: Literal["explanation", "clarify", "recalculated", "unchanged"]
    message: Text
    scan: ScanResponse | None = None


def _verify_sources(root: Path, report: InsightList) -> set[tuple[str, str]]:
    # The panel retains the entire scan when showing an explanation.
    grants = read_grants(root)
    config = load_config(root)
    discovery = report.discovery
    if (config.project, config.snapshot, config.working_crs) != (
        discovery.project, discovery.snapshot, discovery.working_crs,
    ):
        raise LookupError(STALE)
    catalog = discovery_catalog(config, grants=grants, root=root)
    for layer in discovery.layers:
        role = layer.dataset.role
        if (config.layers[role].id_field != layer.id_field or
                catalog.query(config.requirement(role)).candidates != (layer.dataset,)):
            raise LookupError(STALE)
    return grants


class DiscoveryService:
    def __init__(self, root: Path):
        self.root = root
        self._runs: dict[UUID, tuple[float, ScanRequest, InsightList]] = {}
        self._lock = Lock()

    def _expire(self) -> None:
        now = monotonic()
        for key, (deadline, _, _) in list(self._runs.items()):
            if deadline <= now:
                del self._runs[key]

    def _remember(self, body: ScanRequest, report: InsightList) -> None:
        if report.discovery.area is None:
            return
        with self._lock:
            self._expire()
            if len(self._runs) >= MAX_SCANS:
                del self._runs[next(iter(self._runs))]
            self._runs[report.run_id] = (monotonic() + LIFETIME_SECONDS, body, report)

    def scan(self, body: ScanRequest) -> ScanResponse:
        response, report = evaluate_scan(body, self.root)
        self._remember(body, report)
        return response

    def answer(self, question: AreaQuestion) -> AreaAnswer:
        try:
            with self._lock:
                self._expire()
                _, body, report = self._runs[question.run_id]
            return self._answer(question, body, report)
        except (LookupError, OSError, ValueError) as exc:
            raise HTTPException(409, STALE) from exc

    def _answer(self, question: AreaQuestion, body: ScanRequest, report: InsightList) -> AreaAnswer:
        grants = _verify_sources(self.root, report)
        selected = report.resolve(question.evidence_id, grants=grants) if question.evidence_id else None
        intent = discovery_intent(question.question)
        reference = question.model_dump(exclude={"question"})
        if intent.action == "explain":
            if selected is None:
                return AreaAnswer(**reference, status="clarify",
                                  message="Select a finding on the list, then ask about its rank.")
            return AreaAnswer(**reference, status="explanation", message=explain_ranking(report, selected))
        if intent.action == "clarify":
            return AreaAnswer(**reference, status="clarify", message=(
                "Ask about the selected rank or specify a tree radius of 10, 15 or 20 m. "
                "For route corridors, specify 5, 10, 15 or 20 m on each side."
            ))
        if selected and selected.criterion != body.objective:
            return AreaAnswer(**reference, status="clarify",
                              message="Choose a road in the active goal or clear the selection first.")
        if ranked_group(report, body.objective).status != "evaluated":
            return AreaAnswer(**reference, status="clarify",
                              message="This goal needs available data and roads in the selected area.")
        corridor = intent.action == "corridor_radius"
        if corridor and body.objective != "corridor_gap":
            return AreaAnswer(**reference, status="clarify",
                              message="Choose Gap near walking routes before changing the route corridor.")
        key = "corridor_radius_m" if corridor else "tree_radius_m"
        if getattr(body, key) == intent.metres:
            setting = "route corridor on each side" if corridor else "tree radius"
            return AreaAnswer(**reference, status="unchanged",
                              message=f"The {setting} is already {intent.metres} m.")
        updated = ScanRequest.model_validate({
            **body.model_dump(), "request_id": question.request_id, key: intent.metres,
            "compare_radii": False,
        })
        scan, fresh = evaluate_scan(updated, self.root)
        if (fresh.discovery.area != report.discovery.area or
                fresh.discovery.snapshot != report.discovery.snapshot or
                fresh.discovery.project != report.discovery.project):
            raise LookupError(STALE)
        message = explain_change(report, fresh, body.objective, selected)
        self._remember(updated, fresh)
        return AreaAnswer(**reference, status="recalculated", message=message, scan=scan)
