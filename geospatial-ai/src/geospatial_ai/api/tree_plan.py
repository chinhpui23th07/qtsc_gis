"""QTSC-specific planning settings and read-only metadata access."""

from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from geospatial_ai.adapters.qtsc_discovery import load_config
from geospatial_ai.adapters.qtsc_trees import tree_catalog
from geospatial_ai.orchestration.tree_plan import InvalidTreeAnswer, plan_trees
from geospatial_ai.schemas.tree_plan import TreePlan, TreeRequest
from geospatial_ai.semantic.catalog import LocalCatalog

from .discovery import read_grants


def plan_qtsc_trees(request: TreeRequest, root: Path, project: str, crs: str) -> TreePlan:
    def catalog() -> LocalCatalog:
        config = load_config(root)
        if config.project != project or config.working_crs != crs:
            raise ValueError("Inconsistent project settings.")
        return tree_catalog(config, grants=read_grants(root), root=root)

    try:
        return plan_trees(request, project=project, crs=crs, timezone=ZoneInfo("Asia/Ho_Chi_Minh"),
                          get_catalog=catalog)
    except InvalidTreeAnswer as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, ValueError, LookupError) as exc:
        raise HTTPException(503, "Tree planning metadata or project settings are unavailable.") from exc
