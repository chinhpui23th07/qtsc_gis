"""Local tree comparison and stateless checks before redisplaying map evidence."""

import json
from hashlib import sha256
from math import isclose
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import shapely
from fastapi import HTTPException
from pydantic import AwareDatetime, Field
from pyproj import Transformer
from pyproj.exceptions import ProjError
from shapely.errors import GEOSException
from shapely.geometry import mapping

from geospatial_ai.adapters.qtsc_demo import file_version
from geospatial_ai.adapters.qtsc_discovery import load_config
from geospatial_ai.adapters.qtsc_trees import FIELDS, SETTINGS, tree_catalog, tree_requirement
from geospatial_ai.optimization.tree_solver import SearchStatus
from geospatial_ai.orchestration.tree_candidates import RULES
from geospatial_ai.orchestration.tree_optimization import (
    AREA_TOLERANCE_M2, Method, TreeComparison, compare_trees,
)
from geospatial_ai.orchestration.tree_shade import prepare_qtsc_shade
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.dataset import TimeWindow
from geospatial_ai.schemas.tree_plan import TreeRequest
from geospatial_ai.spatial.discovery import polygon_parts

from .contracts import Feature, FeatureCollection
from .discovery import read_grants
from .tree_plan import plan_qtsc_trees


class TreeNotice(Contract):
    request_id: Text
    status: Literal["needs_input", "unsupported", "data_gap"]
    field: Text | None = None
    message: Text


class TreeCheck(Contract):
    request_id: Text = Field(max_length=100)
    instant: AwareDatetime
    stamp: str = Field(pattern="^[0-9a-f]{64}$")


class WebLayout(Contract):
    method: Method
    placed: int
    ids: tuple[str, ...]
    after_m2: float | None
    added_m2: float | None


class WebComparison(TreeCheck):
    status: Literal["compared"] = "compared"
    run_id: UUID
    requested: int
    eligible: int
    witness_size: int
    solver_status: SearchStatus
    upper_m2: float | None
    seed: int
    spacing_m: float
    sidewalk_m2: float
    before_m2: float
    layouts: list[WebLayout]
    best_methods: tuple[str, ...]
    geojson: FeatureCollection
    versions: dict[str, str]
    notice: Text


def _stamp(versions: dict[str, str]) -> str:
    return sha256(json.dumps(versions, sort_keys=True).encode()).hexdigest()


def verify_trees(body: TreeCheck, root: Path) -> TreeCheck:
    """A fingerprint is never a grant. Query all six currently authorized versions again."""
    try:
        config = load_config(root)
        catalog = tree_catalog(config, grants=read_grants(root), root=root)
        versions = {"screening": file_version(root / RULES), "scenario": file_version(root / SETTINGS)}
        for role in FIELDS:
            need = tree_requirement(role, TimeWindow(start=body.instant), config)
            layer, = catalog.query(need).candidates
            if layer.dataset_id != "qtsc_tree_demo_" + role:
                raise LookupError
            versions[role] = layer.dataset_version
        if _stamp(versions) != body.stamp:
            raise LookupError
    except (OSError, ValueError, LookupError, TypeError) as exc:
        raise HTTPException(409, "Tree inputs or access changed. Run a new comparison.") from exc
    return body


def present_trees(request_id: str, comparison: TreeComparison) -> WebComparison:
    run = comparison.run
    pool = run.screening.result
    project = Transformer.from_crs(32648, 4326, always_xy=True)
    sunny = shapely.STRtree(list(polygon_parts(run.scene.sidewalks.difference(run.scene.before))))
    features = []
    # Use run-local IDs. Internal grid keys contain projected coordinates.
    keys = sorted({key for row in comparison.layouts for key in row.ids})
    labels = {key: f"tree-{i}" for i, key in enumerate(keys, 1)}
    gains = {}
    for key, label in labels.items():
        site = pool.candidates[key]
        shadow = run.candidate_shadow(key)
        parts = sunny.geometries[sunny.query(shadow)]
        polygons = [p for g in shapely.intersection(parts, shadow) for p in polygon_parts(g)]
        added = shapely.union_all(polygons)
        gains[key] = added.area
        point = shapely.transform(site.point, project.transform, interleaved=False)
        features.append(Feature(
            id=label, geometry=mapping(point),
            properties={"kind": "tree", "segment": site.segment_id, "added_m2": added.area,
                        "nearest_m": site.existing_distance_m},
        ))
        if polygons:
            web = shapely.orient_polygons(shapely.transform(added, project.transform, interleaved=False))
            features.append(Feature(id=label + "-shade", geometry=mapping(web),
                                    properties={"kind": "added_shade", "target_id": label}))

    layouts = []
    for row in comparison.layouts:
        change = row.change
        if change and not isclose(sum(gains[k] for k in row.ids), change.added.area,
                                  abs_tol=AREA_TOLERANCE_M2, rel_tol=0):
            raise ValueError("Map evidence differs from the full layout.")
        layouts.append(WebLayout(
            method=row.method, placed=row.placed, ids=tuple(labels[key] for key in row.ids),
            after_m2=change.after.area if change else None, added_m2=change.added.area if change else None,
        ))
    versions = run.screening.versions
    return WebComparison(
        request_id=request_id, run_id=uuid4(), instant=run.instant, stamp=_stamp(versions),
        requested=pool.requested, eligible=comparison.eligible, witness_size=len(pool.witness),
        solver_status=comparison.status, upper_m2=comparison.upper_m2, seed=comparison.seed,
        spacing_m=pool.new_spacing_m, sidewalk_m2=run.scene.sidewalks.area,
        before_m2=run.scene.before.area, layouts=layouts, best_methods=comparison.best_methods,
        geojson=FeatureCollection(features=features), versions=versions,
        notice="Simulated sidewalks and crowns, estimated sun and building heights. "
               "Verify utilities, soil, access and setbacks on site.",
    )


def optimize_trees(body: TreeRequest, root: Path, project: str, crs: str) -> WebComparison | TreeNotice:
    plan = plan_qtsc_trees(body, root, project, crs)
    if plan.status != "metadata_matched":
        return TreeNotice(request_id=body.request_id, status=plan.status, field=plan.field, message=plan.message)
    stated = plan.goal.intent.stated
    if stated.constraints or stated.priorities or plan.goal.primary_metric != "shaded_area":
        return TreeNotice(request_id=body.request_id, status="unsupported",
                          message="Use shaded sidewalk area without extra constraints for this demo.")
    try:
        run = prepare_qtsc_shade(plan, root=root, grants=read_grants(root))
        result = present_trees(body.request_id, compare_trees(run, seed=42))
        verify_trees(TreeCheck(request_id=body.request_id, stamp=result.stamp, instant=result.instant), root)
        return result
    except (OSError, LookupError, ValueError, TypeError, GEOSException, ProjError) as exc:
        raise HTTPException(503, "Tree comparison inputs could not be verified.") from exc
