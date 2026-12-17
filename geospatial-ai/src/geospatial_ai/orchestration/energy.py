"""Run the two daily discovery checks against a freshly authorized B08 snapshot."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from geopandas import GeoSeries

from geospatial_ai.adapters.qtsc_discovery import read_layer
from geospatial_ai.adapters.qtsc_energy import FOLDER, ROOT, EnergyInputs, verified_inputs
from geospatial_ai.insights.energy import Ranking, rank_buildings
from geospatial_ai.schemas.discovery import DiscoveryRequest, SelectedArea
from geospatial_ai.schemas.energy import EnergyRules, Metric
from geospatial_ai.spatial.discovery import area_intersections, select_area

RULES = Path("configs/qtsc_energy_thresholds.json")


@dataclass(frozen=True)
class EnergyDiscovery:
    source: dict
    rules: EnergyRules
    rules_sha256: str
    rankings: dict[Metric, Ranking]


def _rank(root: Path, data: EnergyInputs, building_ids: set[str] | None) -> EnergyDiscovery:
    raw = (root / RULES).read_bytes()
    rules = EnergyRules.model_validate_json(raw)
    rankings = rank_buildings(data.readings(), rules, building_ids=building_ids)
    return EnergyDiscovery(data.metadata, rules, sha256(raw).hexdigest(), rankings)


def discover_energy(root: Path = ROOT, *, building_ids: set[str] | None = None) -> EnergyDiscovery:
    return _rank(root, verified_inputs(root / FOLDER, root), building_ids)


def discover_energy_area(request: DiscoveryRequest, root: Path = ROOT
                         ) -> tuple[EnergyDiscovery, SelectedArea | None, GeoSeries]:
    """Use one authorization snapshot for the table, boundary and full building footprints."""
    data = verified_inputs(root / FOLDER, root)
    _, sites = read_layer(data.config, data.catalog, "boundary", root)
    if len(sites) != 1:
        raise ValueError("Expected a single project boundary.")
    scope = select_area(request, sites.iloc[0], data.config.working_crs)
    if scope is None:
        return _rank(root, data, set()), None, data.buildings.iloc[:0]
    area, surface = scope
    # An edge or point contact does not include a building. Never prorate its daily totals.
    selected = area_intersections(data.buildings, surface)
    footprints = data.buildings.loc[selected.index]
    return _rank(root, data, set(footprints.index)), area, footprints
