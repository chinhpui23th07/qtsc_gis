"""Prepare a reusable, versioned QTSC shade comparison for a confirmed instant."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from shapely import Point
from shapely.affinity import translate

from geospatial_ai.adapters.qtsc_discovery import ROOT
from geospatial_ai.schemas.tree_plan import TreePlan
from geospatial_ai.spatial.tree_shade import (
    ShadeChange, ShadeScene, Sun, Surface, grid_convergence, prepare_shade,
)

from .tree_candidates import CandidateRun, load_tree_inputs, screen_inputs


@dataclass(frozen=True)
class ShadeRun:
    instant: datetime
    screening: CandidateRun
    scene: ShadeScene
    template_shadow: Surface

    def candidate_shadow(self, key: str) -> Surface:
        site = self.screening.result.candidates.get(key)
        if not site or site.state != "eligible_demo":
            raise ValueError("Expected an eligible candidate ID.")
        return translate(self.template_shadow, site.point.x, site.point.y)

    def evaluate(self, ids: tuple[str, ...]) -> ShadeChange:
        self.screening.result.validate_layout(ids)
        return self.scene.measure({key: self.candidate_shadow(key) for key in ids})


def prepare_qtsc_shade(plan: TreePlan, *, grants: set[tuple[str, str]], root: Path = ROOT) -> ShadeRun:
    inputs = load_tree_inputs(plan, grants=grants, root=root, include_shade=True)
    layers = inputs.layers
    solar = layers["solar_position"]
    if len(solar) != 1:
        raise LookupError("Expected one solar sample for the selected instant.")
    sample = solar.iloc[0]
    template = layers["proposed_canopy"].iloc[0]
    # B07.2 anchors the movable template at the site centroid.
    origin = Point(template.center_x, template.center_y)
    sun = Sun(float(sample.azimuth), float(sample.elevation), grid_convergence(origin))
    dx, dy = sun.offset(template.height)
    relative = translate(template.geometry, -origin.x, -origin.y)
    scene = prepare_shade(
        layers["sidewalks"].set_index("segment_id").geometry,
        layers["buildings"].set_index("building_id"),
        layers["existing_canopy"].set_index("tree_id"), sun,
    )
    return ShadeRun(datetime.fromisoformat(sample.timestamp), screen_inputs(inputs), scene,
                    translate(relative, dx, dy))
