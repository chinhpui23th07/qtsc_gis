"""Read-only metadata checks. Actual map operations always validate their inputs again."""

import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from geospatial_ai.agents.datasets import pole_requirements
from geospatial_ai.agents.intent import EVALUATE, OPTIMIZE
from geospatial_ai.semantic.catalog import LocalCatalog

from .assistant_tools import MapTool

Blocker = Literal["access_denied", "data_gap"]


def _grants(path: Path) -> set[tuple[str, str]]:
    if not path.is_file():
        return set()
    pins = json.loads(path.read_bytes())
    if not isinstance(pins, dict) or not all(isinstance(v, str) for v in pins.values()):
        raise ValueError("Invalid grant file.")
    return set(pins.items())


def check_inputs(tool: MapTool, root: Path) -> Blocker | None:
    """Check metadata for the requested tool only. Never expose paths or hidden records."""
    try:
        configs = root / "configs"
        if tool.task == EVALUATE:
            pins = _grants(configs / "qtsc_demo_grants.json")
            if not pins:
                return "access_denied"
            project = json.loads((configs / "qtsc_demo.json").read_bytes())
            catalog = LocalCatalog.from_json(root / "data/demo/qtsc-v1/catalog.json", grants=pins)
            needs = pole_requirements(project["area"], project["crs"],
                                      datetime.fromisoformat(project["snapshot"]), demo=True)
            return None if all(len(catalog.query(n).candidates) == 1 for n in needs) else "data_gap"

        # Existing scans are checked against the selected run in /discover/follow-up.
        if tool.selection == "finding":
            return None
        from geospatial_ai.adapters.qtsc_discovery import discovery_catalog, load_config
        from geospatial_ai.schemas.discovery import DEPENDENCIES

        config = load_config(root)
        pins = _grants(configs / "qtsc_discovery_grants.local.json")
        if tool.task == OPTIMIZE:
            from geospatial_ai.adapters.qtsc_trees import (
                BUNDLE, FIELDS, HEIGHTS, SETTINGS, SOURCES, TreeScenario, tree_catalog, tree_grants,
                tree_requirement,
            )
            from geospatial_ai.schemas.dataset import TimeWindow

            allowed = tree_grants(root)
            if not allowed.get(BUNDLE) or not allowed.get(HEIGHTS):
                return "access_denied"
            roles = SOURCES
        else:
            roles = ("boundary", *DEPENDENCIES[tool.group])
        for role in roles:
            layer = config.layers[role]
            if (layer.dataset_id, layer.dataset_version) not in pins:
                return "access_denied"
        if tool.task == OPTIMIZE:
            scenario = TreeScenario.model_validate_json((root / SETTINGS).read_bytes())
            catalog = tree_catalog(config, grants=pins, root=root)
            # Only check that the demo can open. The planner validates the actual chosen time.
            when = TimeWindow(start=scenario.start)
            for role in FIELDS:
                if len(catalog.query(tree_requirement(role, when, config)).candidates) != 1:
                    return "data_gap"
        else:
            catalog = discovery_catalog(config, grants=pins, root=root)
            for role in roles:
                matches = catalog.query(config.requirement(role)).candidates
                if len(matches) != 1 or matches[0].dataset_id != config.layers[role].dataset_id:
                    return "data_gap"
        return None
    except PermissionError:
        return "access_denied"
    except (OSError, LookupError, TypeError, ValueError):
        return "data_gap"
