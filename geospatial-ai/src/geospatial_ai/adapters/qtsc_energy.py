"""B08.1: private, simulated daily electricity and grid emissions by building ID."""

import csv
import hashlib
import io
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from geopandas import GeoSeries
from pydantic import Field, PositiveInt, TypeAdapter

from geospatial_ai.adapters.qtsc_discovery import ROOT, DiscoveryConfig, discovery_catalog, load_config, read_layer
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.energy import DailyEnergy
from geospatial_ai.semantic.catalog import LocalCatalog

SETTINGS = Path("configs/qtsc_energy_demo.json")
FOLDER = Path("data/demo/qtsc-energy-v1")
TABLE = "building_energy.csv"
COLUMNS = ("building_id", "day_local", "status", "energy_kwh_day", "renewable_percent",
           "grid_kwh_day", "grid_kg_co2_per_kwh", "co2_kg_day")


class EnergySettings(Contract):
    scenario: Literal["qtsc-energy-v1"]
    status: Literal["simulated"]
    seed: int
    daily_kwh_min: PositiveInt
    daily_kwh_max: PositiveInt
    renewable_percent_max: int = Field(ge=0, le=100)
    grid_kg_co2_per_kwh: Decimal = Field(gt=0, decimal_places=4)
    reference_building_id: str = Field(pattern=r"^B[0-9]{3}$")
    reference_daily_kwh: PositiveInt
    reference_renewable_percent: int = Field(ge=0, le=100)
    reference_source: Text


def simulated_table(ids: Iterable[str], day: str, settings: EnergySettings) -> bytes:
    keys = sorted(ids)
    if not keys or len(keys) != len(set(keys)) or any(not re.fullmatch(r"B[0-9]{3}", k) for k in keys):
        raise ValueError("Expected nonempty, unique QTSC building IDs.")
    if settings.reference_building_id not in keys:
        raise ValueError("Reference building is missing from the authorized snapshot.")
    span = settings.daily_kwh_max - settings.daily_kwh_min + 1
    if span < 1:
        raise ValueError("Invalid daily electricity range.")

    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(COLUMNS)
    for key in keys:
        if key == settings.reference_building_id:
            kwh = settings.reference_daily_kwh
            renewable = settings.reference_renewable_percent
        else:
            # Each building gets a stable pair, even if another feature is added or removed.
            digest = hashlib.sha256(f"{settings.scenario}:{settings.seed}:{key}".encode()).digest()
            kwh = settings.daily_kwh_min + int.from_bytes(digest[:8], "big") % span
            renewable = int.from_bytes(digest[8:16], "big") % (settings.renewable_percent_max + 1)
        grid = Decimal(kwh * (100 - renewable)) / 100
        co2 = (grid * settings.grid_kg_co2_per_kwh).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        writer.writerow((key, day, settings.status, kwh, renewable, f"{grid:.2f}",
                         settings.grid_kg_co2_per_kwh, co2))
    return stream.getvalue().encode("utf-8")


@dataclass(frozen=True)
class EnergyInputs:
    table: bytes
    metadata: dict
    buildings: GeoSeries
    config: DiscoveryConfig
    catalog: LocalCatalog

    def readings(self) -> list[DailyEnergy]:
        records = csv.DictReader(io.StringIO(self.table.decode("utf-8")))
        return [DailyEnergy.model_validate(row) for row in records]


def _inputs(root: Path) -> EnergyInputs:
    """Resolve current discovery permissions before deriving any private IDs."""
    config = load_config(root)
    settings_bytes = (root / SETTINGS).read_bytes()
    settings = EnergySettings.model_validate_json(settings_bytes)
    grant_path = root / "configs/qtsc_discovery_grants.local.json"
    pins = TypeAdapter(dict[Text, Text]).validate_json(grant_path.read_bytes())
    catalog = discovery_catalog(config, grants=set(pins.items()), root=root)
    layer, buildings = read_layer(config, catalog, "buildings", root)
    day = config.snapshot.date().isoformat()
    table = simulated_table(buildings.index, day, settings)
    metadata = {
        "scenario": settings.scenario, "status": settings.status, "project": config.project,
        "day_local": day, "snapshot": config.snapshot.isoformat(), "crs": config.working_crs,
        "source_dataset": layer.dataset_id, "source_version": layer.dataset_version,
        "join": "building_id = buildings.source_id", "row_count": len(buildings),
        "settings_sha256": hashlib.sha256(settings_bytes).hexdigest(),
        "reference_source": settings.reference_source, "seed": settings.seed,
        "table": TABLE, "table_sha256": hashlib.sha256(table).hexdigest(),
        "limitations": "Synthetic daily totals for display only. No telemetry, forecasts or recommendations.",
    }
    return EnergyInputs(table, metadata, buildings, config, catalog)


def snapshot(root: Path = ROOT) -> tuple[bytes, dict]:
    data = _inputs(root)
    return data.table, data.metadata


def verified_inputs(folder: Path, root: Path) -> EnergyInputs:
    """Fail closed on changed grants, building IDs, settings or simulated values."""
    expected = _inputs(root)
    metadata = json.loads((folder / "manifest.json").read_bytes())
    table = (folder / TABLE).read_bytes()
    if metadata != expected.metadata or table != expected.table:
        raise ValueError("The local energy snapshot no longer matches its inputs.")
    return expected


def verify(folder: Path, root: Path = ROOT) -> dict:
    return verified_inputs(folder, root).metadata


def read_daily_energy(root: Path = ROOT) -> tuple[list[DailyEnergy], dict]:
    """Parse exactly the authorized bytes checked above, without reopening the file."""
    data = verified_inputs(root / FOLDER, root)
    return data.readings(), data.metadata
