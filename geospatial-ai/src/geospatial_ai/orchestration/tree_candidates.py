"""Run the separate B07 screening stage on a locally confirmed plan."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import geopandas as gpd
import pandas as pd

from geospatial_ai.adapters.qtsc_discovery import ROOT, load_config
from geospatial_ai.adapters.qtsc_trees import SETTINGS, TreeScenario, read_tree_layer
from geospatial_ai.schemas.tree_plan import TreePlan
from geospatial_ai.spatial.tree_candidates import Screening, ScreeningRules, screen_candidates

RULES = Path("configs/qtsc_tree_screening.json")


@dataclass(frozen=True)
class CandidateRun:
    result: Screening
    rules: ScreeningRules
    versions: dict[str, str]
    matched_segments: int
    missing_segments: int


@dataclass(frozen=True)
class TreeInputs:
    requested: int
    scenario: TreeScenario
    rules: ScreeningRules
    versions: dict[str, str]
    layers: dict[str, pd.DataFrame]


def load_tree_inputs(plan: TreePlan, *, grants: set[tuple[str, str]], root: Path,
                     include_shade: bool) -> TreeInputs:
    """Consume a server-side plan only. Recheck permission and version for each GIS input."""
    stated = plan.goal.intent.stated
    if (plan.status != "metadata_matched" or plan.goal.primary_metric != "shaded_area"
            or not stated.quantity or not stated.scope or stated.scope.casefold() != "qtsc"
            or stated.constraints or stated.priorities):
        raise ValueError("Confirm a supported QTSC area request without additional constraints.")
    bindings = {entry.requirement.role: entry for entry in plan.shade_inputs}
    if set(bindings) != {"sidewalks", "existing_canopy", "proposed_canopy", "buildings", "solar_position"}:
        raise ValueError("Incomplete shade bindings.")
    when = bindings["sidewalks"].requirement.when
    if not when or when.end or any(e.requirement.when != when for e in plan.shade_inputs):
        raise ValueError("Expected one common analysis instant.")

    config = load_config(root)
    settings = (root / SETTINGS).read_bytes()
    scenario = TreeScenario.model_validate_json(settings)
    raw = (root / RULES).read_bytes()
    rules = ScreeningRules.model_validate_json(raw)
    versions = {"screening": sha256(raw).hexdigest(), "scenario": sha256(settings).hexdigest()}
    layers = {}
    roles = ("survey_zones", "sidewalks", "existing_canopy", "proposed_canopy")
    if include_shade:
        roles += ("buildings", "solar_position")
    for role in roles:
        meta, layers[role] = read_tree_layer(role, when, config=config, grants=grants, root=root)
        if role in bindings:
            entry = bindings[role]
            if (entry.dataset_id, entry.dataset_version) != (meta.dataset_id, meta.dataset_version):
                raise LookupError("Tree input changed since planning.")
        versions[role] = meta.dataset_version
    return TreeInputs(stated.quantity.value, scenario, rules, versions, layers)


def screen_inputs(inputs: TreeInputs) -> CandidateRun:
    layers, scenario = inputs.layers, inputs.scenario
    zones = layers["survey_zones"].set_index("segment_id").geometry
    walks = layers["sidewalks"].set_index("segment_id").geometry
    trees = layers["existing_canopy"].set_index("tree_id")
    centres = gpd.GeoSeries(gpd.points_from_xy(trees.center_x, trees.center_y),
                            crs=trees.crs, index=trees.index)
    result = screen_candidates(
        zones, walks, centres, requested=inputs.requested, rules=inputs.rules,
        strip_width_m=scenario.survey_strip_width_m, existing_radius_m=scenario.existing_radius_m,
        proposed_radius_m=scenario.proposed_radius_m,
    )
    matched = len(zones.index.intersection(walks.index))
    return CandidateRun(result, inputs.rules, inputs.versions, matched, len(zones) - matched)


def screen_qtsc_trees(plan: TreePlan, *, grants: set[tuple[str, str]], root: Path = ROOT) -> CandidateRun:
    return screen_inputs(load_tree_inputs(plan, grants=grants, root=root, include_shade=False))
