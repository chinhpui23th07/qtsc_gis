"""Browser presentation of daily building rankings. Geometry is WGS84 lon/lat."""

from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import Field
from pyproj.exceptions import ProjError
from shapely import orient_polygons
from shapely.errors import GEOSException
from shapely.geometry import mapping, shape

from geospatial_ai.insights.energy import Finding
from geospatial_ai.orchestration.energy import discover_energy_area
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.schemas.energy import Level

from .contracts import Feature, FeatureCollection


class EnergyRequest(Contract):
    request_id: Text = Field(max_length=100)
    selection: DiscoveryRequest


class Reading(Contract):
    value: float
    level: Level
    rank: int
    threshold: float
    reason: Text


class EnergyBuilding(Contract):
    building_id: str
    marker: tuple[float, float]
    energy: Reading
    co2: Reading
    grid_kwh_day: float
    renewable_percent: int
    grid_kg_co2_per_kwh: float


class Limits(Contract):
    warning_from: float
    high_from: float


class EnergyResponse(Contract):
    request_id: str
    run_id: UUID
    day_local: date
    area_m2: float | None
    clipped: bool
    energy_limits: Limits
    co2_limits: Limits
    buildings: list[EnergyBuilding]
    geojson: FeatureCollection


def _reading(item: Finding) -> Reading:
    return Reading(value=float(item.value), level=item.level, rank=item.rank,
                   threshold=float(item.threshold), reason=item.reason)


def energy_scan(body: EnergyRequest, root: Path) -> EnergyResponse:
    try:
        report, area, footprints = discover_energy_area(body.selection, root)
        features = []
        buildings = []
        if area:
            features.append(Feature(id="scope", properties={"kind": "boundary"},
                                    geometry=mapping(orient_polygons(shape(area.geometry.model_dump())))))
            carbon = {f.reading.building_id: f for f in report.rankings["co2_kg_day"].items}
            web = footprints.to_crs("EPSG:4326")
            for finding in report.rankings["energy_kwh_day"].items:
                row = finding.reading
                key = row.building_id
                polygon = orient_polygons(web.loc[key])
                anchor = polygon.representative_point()
                features.append(Feature(id=key, properties={"kind": "building"}, geometry=mapping(polygon)))
                buildings.append(EnergyBuilding(
                    building_id=key, marker=(anchor.x, anchor.y), energy=_reading(finding),
                    co2=_reading(carbon[key]), grid_kwh_day=float(row.grid_kwh_day),
                    renewable_percent=row.renewable_percent,
                    grid_kg_co2_per_kwh=float(row.grid_kg_co2_per_kwh),
                ))
        return EnergyResponse(
            request_id=body.request_id, run_id=uuid4(), day_local=report.source["day_local"],
            area_m2=area.area_m2 if area else None, clipped=bool(area and area.clipped),
            energy_limits=Limits(**report.rules.energy_kwh_day.model_dump()),
            co2_limits=Limits(**report.rules.co2_kg_day.model_dump()),
            buildings=buildings, geojson=FeatureCollection(features=features),
        )
    except (OSError, LookupError, ValueError, ProjError, GEOSException) as exc:
        raise HTTPException(503, "Cannot verify local building data or access.") from exc
