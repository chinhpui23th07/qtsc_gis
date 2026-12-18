"""Local B03 service. Run with python -m uvicorn geospatial_ai.api.app:app."""

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pyproj import Transformer
from pyproj.exceptions import ProjError

from geospatial_ai.agents.assistant import AssistantError
from geospatial_ai.orchestration.assistant import suggest
from geospatial_ai.schemas.assistant import ChatReply, ChatRequest
from geospatial_ai.agents.pole_followup import followup
from geospatial_ai.agents.pole_request import pole_request
from geospatial_ai.insights.pole import explain
from geospatial_ai.optimization.pole import SearchSettings, find_nearby
from geospatial_ai.orchestration.pole import demo_layer_reader, evaluate_pole
from geospatial_ai.schemas.pole import PolePoint, PoleRules
from geospatial_ai.schemas.tree_plan import TreePlan, TreeRequest
from geospatial_ai.semantic.catalog import LocalCatalog

from .contracts import Analysis, AnalyzeRequest, Comparison, DecisionAnalysis, FollowUp, MapPoint
from .discovery import ScanRequest, ScanResponse
from .discovery_followup import AreaAnswer, AreaQuestion, DiscoveryService
from .energy import EnergyRequest, EnergyResponse, energy_scan
from .geojson import on_map_boundary, present
from .tree_plan import plan_qtsc_trees
from .tree_optimization import TreeCheck, TreeNotice, WebComparison, optimize_trees, verify_trees

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = {
    "question": {"value": {
        "question": "Can I install a utility pole here?",
        "point": {"type": "Point", "coordinates": [106.62875675019478, 10.854109865341961]},
    }},
    "map": {"value": {
        "action": "evaluate_utility_pole",
        "point": {"type": "Point", "coordinates": [106.62879333277269, 10.854109671710061]},
    }},
    "missing_point": {"value": {"question": "Can I install a utility pole here?"}},
    "alternative": {"value": {
        "question": "Find a better spot nearby.",
        "point": {"type": "Point", "coordinates": [106.62875675019478, 10.854109865341961]},
    }},
}


def create_app(root: Path = ROOT) -> FastAPI:
    app = FastAPI(title="Spatial Insight Engine", version="1.0",
                  description="Local QTSC point and area analysis. Use WGS84 longitude, latitude.")
    app.add_middleware(
        CORSMiddleware, allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
        allow_methods=["POST"], allow_headers=["Content-Type"],
    )
    configs = root / "configs"
    folder = root / "data/demo/qtsc-v1"
    project = json.loads((configs / "qtsc_demo.json").read_text())
    area, crs = project["area"], project["crs"]
    snapshot = datetime.fromisoformat(project["snapshot"])
    project_point = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    to_web = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Do not echo raw inputs, including nonfinite numbers, in error responses.
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()
        ]})

    discovery = DiscoveryService(root)

    @app.post("/assistant", summary="Ask for guidance without uploading GIS data")
    async def assistant(body: ChatRequest) -> ChatReply:
        try:
            return await suggest(body, root)
        except AssistantError as exc:
            code = str(exc)
            status = {"rate_limit": 429, "private_text": 422, "timeout": 504}.get(code, 503)
            raise HTTPException(status, code) from None

    @app.post("/discover", summary="Discover ranked findings in a QTSC area")
    def discover(body: ScanRequest) -> ScanResponse:
        return discovery.scan(body)

    @app.post("/discover/energy", summary="Rank daily electricity and grid emissions by building")
    def energy(body: EnergyRequest) -> EnergyResponse:
        return energy_scan(body, root)

    @app.post("/discover/follow-up", summary="Explain a finding or recalculate a radius")
    def area_follow_up(body: AreaQuestion) -> AreaAnswer:
        return discovery.answer(body)

    @app.post("/trees/plan", summary="Clarify tree planting goals and check shade metadata")
    def tree_plan(body: TreeRequest) -> TreePlan:
        return plan_qtsc_trees(body, root, area, crs)

    @app.post("/trees/optimize", summary="Compare planting layouts at one confirmed instant")
    def tree_optimization(body: TreeRequest) -> WebComparison | TreeNotice:
        return optimize_trees(body, root, area, crs)

    @app.post("/trees/verify", summary="Check current read access before reusing a comparison")
    def tree_verify(body: TreeCheck) -> TreeCheck:
        return verify_trees(body, root)

    @app.post("/analyze", summary="Evaluate a proposed utility pole at one map point")
    def analyze(
        body: Annotated[AnalyzeRequest, Body(openapi_examples=EXAMPLES)],
    ) -> DecisionAnalysis | Analysis | FollowUp:
        decision = followup(body.question) if body.question else None
        if decision and decision.tool == "clarify":
            return FollowUp(
                request_id=body.request_id, status="needs_input", field="goal",
                message="Explain this point or find the nearest point that improves 2D clearance?",
            )
        if body.question is not None and decision is None:
            intent = pole_request(body.question, area)
            if intent == "unsupported":
                return FollowUp(
                    request_id=body.request_id, status="unsupported",
                    message="This demo supports a single utility pole evaluation at QTSC.",
                )
            if intent == "clarify":
                return FollowUp(
                    request_id=body.request_id, status="needs_input", field="action",
                    message="Do you want to evaluate a utility pole at a selected point?",
                )
        if body.point is None:
            return FollowUp(
                request_id=body.request_id, status="needs_input", field="point",
                message="Select a point on the QTSC map to evaluate the proposed utility pole.",
            )
        try:
            xy = project_point.transform(*body.point.coordinates, errcheck=True)
        except ProjError as exc:
            raise HTTPException(422, "The point cannot be projected to the project CRS.") from exc
        point = PolePoint(crs=crs, coordinates=xy)
        try:
            # Refresh access for each request. Only the service chooses versions and rules.
            grants = set(json.loads((configs / "qtsc_demo_grants.json").read_text()).items())
            catalog = LocalCatalog.from_json(folder / "catalog.json", grants=grants)
            rules = PoleRules.model_validate_json((configs / "pole_demo_rules.json").read_bytes())
            read = demo_layer_reader(folder, catalog, area, crs, snapshot)
            result = evaluate_pole(
                point, rules, snapshot=snapshot, read=read,
                on_display_edge=lambda site: on_map_boundary(site, body.point, to_web),
            )
            analysis = present(result, body.point, area, body.request_id)
            if decision is None:
                return analysis
            comparison = None
            if decision.tool == "find_nearby":
                settings = SearchSettings.model_validate_json((configs / "pole_search.json").read_bytes())
                search = find_nearby(result, read, settings)
                candidate = None
                if search.candidate:
                    coords = to_web.transform(*search.candidate.point.coordinates, errcheck=True)
                    marker = MapPoint(type="Point", coordinates=coords)
                    candidate = present(search.candidate, marker, area, body.request_id)
                comparison = Comparison(
                    status=search.status, message=search.message, sampled=search.sampled,
                    radius_m=settings.radius_m, step_m=settings.step_m, search_version=settings.version,
                    minimum_gain_m=settings.minimum_gain_m, shift_m=search.shift_m, candidate=candidate,
                )
            return DecisionAnalysis(**analysis.model_dump(), explanation=explain(result, decision.focus),
                                    comparison=comparison)
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "The local demo configuration or catalog is unavailable.") from exc

    return app


app = create_app()
