"""Offline B08.1 checks. No telemetry, portal, browser or model access."""

import csv
import json
import shutil
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest
from pydantic import ValidationError

from experiments.prepare_qtsc_energy import build
from geospatial_ai.adapters.qtsc_energy import (
    FOLDER, ROOT, SETTINGS, TABLE, EnergySettings, simulated_table, verify,
)
from geospatial_ai.orchestration.energy import RULES, discover_energy

OPTIONS = EnergySettings.model_validate_json((ROOT / SETTINGS).read_bytes())
DAY = "2026-12-15"


def rows(data):
    return {row["building_id"]: row for row in csv.DictReader(data.decode().splitlines())}


def test_stable_by_building_id():
    order = ["B002", "B137", "B001"]
    records = simulated_table(order, DAY, OPTIONS)
    assert simulated_table(reversed(order), DAY, OPTIONS) == records
    extended = rows(simulated_table(order + ["B003"], DAY, OPTIONS))
    assert {key: extended[key] for key in order} == rows(records)
    assert all(r["status"] == "simulated" and r["day_local"] == DAY for r in extended.values())


def test_tma_baseline_and_formula():
    records = rows(simulated_table(["B137", "B001", "B002"], DAY, OPTIONS))
    ref = records["B137"]
    assert (ref["energy_kwh_day"], ref["renewable_percent"], ref["grid_kwh_day"],
            ref["grid_kg_co2_per_kwh"], ref["co2_kg_day"]) == ("12500", "12", "11000.00", "0.42", "4620.00")
    for row in records.values():
        demand = Decimal(row["energy_kwh_day"])
        renewables = demand * Decimal(row["renewable_percent"]) / 100
        assert Decimal(row["grid_kwh_day"]) == demand - renewables
        expected = (demand - renewables) * Decimal("0.42")
        assert Decimal(row["co2_kg_day"]) == expected.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@pytest.mark.parametrize("percent,expected", [(0, "0.05"), (100, "0.00")])
def test_round_half_up_and_fully_renewable(percent, expected):
    settings = OPTIONS.model_copy(update={"reference_daily_kwh": 1, "reference_renewable_percent": percent,
                                          "grid_kg_co2_per_kwh": Decimal("0.045")})
    assert rows(simulated_table(["B137"], DAY, settings))["B137"]["co2_kg_day"] == expected


@pytest.mark.parametrize("ids", [[], ["B001"], ["B137", ""], ["B137", "B137"], ["B137", "137"]])
def test_bad_keys_are_rejected(ids):
    with pytest.raises(ValueError):
        simulated_table(ids, DAY, OPTIONS)


@pytest.mark.parametrize("changes", [{"status": "measured"}, {"renewable_percent_max": 101},
                                     {"grid_kg_co2_per_kwh": -1}, {"reference_daily_kwh": 0}])
def test_settings_validation(changes):
    with pytest.raises(ValidationError):
        EnergySettings.model_validate({**OPTIONS.model_dump(), **changes})


@pytest.fixture
def project(tmp_path: Path):
    for relative in (SETTINGS, "configs/qtsc_discovery.json", "configs/qtsc_discovery_grants.local.json",
                     "data/demo/qtsc-v1/catalog.json", "data/demo/qtsc-v1/buildings.gpkg"):
        path = ROOT / relative
        if not path.is_file():
            pytest.skip("Private discovery inputs are not installed.")
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    return tmp_path


def test_build_verify_and_refuse_changes(project):
    folder = project / FOLDER
    result = build(folder, project)
    data = folder / TABLE
    assert len(rows(data.read_bytes())) == result["row_count"] == 209
    assert result["status"] == "simulated" and result["crs"] == "EPSG:32648"
    assert build(folder, project) == result
    data.write_bytes(b"modified")
    with pytest.raises(ValueError, match="no longer matches"):
        build(folder, project)
    assert data.read_bytes() == b"modified"


def test_revoked_grants_block_old_snapshot(project):
    folder = project / FOLDER
    build(folder, project)
    (project / "configs/qtsc_discovery_grants.local.json").write_text("{}")
    with pytest.raises(LookupError):
        verify(folder, project)


def test_changed_settings_require_new_snapshot(project):
    folder = project / FOLDER
    build(folder, project)
    path = project / SETTINGS
    path.write_text(json.dumps({**json.loads(path.read_text()), "seed": 5}))
    with pytest.raises(ValueError, match="no longer matches"):
        verify(folder, project)


def test_energy_discovery_matches_independent_daily_counts(project):
    shutil.copyfile(ROOT / RULES, project / RULES)
    meta = build(project / FOLDER, project)
    result = discover_energy(project)
    assert result.source == meta
    assert result.source["status"] == "simulated"
    original = rows((project / FOLDER / TABLE).read_bytes())
    for metric, warning, high in (("energy_kwh_day", 10000, 12000), ("co2_kg_day", 3500, 4500)):
        values = {key: Decimal(row[metric]) for key, row in original.items()}
        ranking = result.rankings[metric]
        assert len(ranking.items) == len(values)
        assert {f.reading.building_id for f in ranking.items} == set(values)
        for f in ranking.items:
            value = values[f.reading.building_id]
            assert f.value == value
            assert f.rank == 1 + sum(other > value for other in values.values())
            assert f.level == ("normal", "warning", "high")[(value >= warning) + (value >= high)]
            assert f.threshold == (high if value >= high else warning)
            assert f.reading.day_local.isoformat() == meta["day_local"]


def test_new_thresholds_change_one_metric_only(project):
    config = project / RULES
    shutil.copyfile(ROOT / RULES, config)
    build(project / FOLDER, project)
    before = discover_energy(project)
    limits = json.loads(config.read_text())
    limits["energy_kwh_day"] = {"warning_from": 15000, "high_from": 17000}
    config.write_text(json.dumps(limits))
    after = discover_energy(project)
    assert before.source == after.source and before.rules_sha256 != after.rules_sha256
    assert before.rankings["co2_kg_day"] == after.rankings["co2_kg_day"]
    assert before.rankings["energy_kwh_day"].select("alerts")
    assert not after.rankings["energy_kwh_day"].select("alerts")
    assert [item.rank for item in before.rankings["energy_kwh_day"].items] == [
        item.rank for item in after.rankings["energy_kwh_day"].items]


@pytest.mark.parametrize("change", ["grants", "csv", "manifest"])
def test_discovery_revalidates_each_read(project, change):
    shutil.copyfile(ROOT / RULES, project / RULES)
    build(project / FOLDER, project)
    discover_energy(project)
    if change == "grants":
        (project / "configs/qtsc_discovery_grants.local.json").write_text("{}")
    elif change == "csv":
        (project / FOLDER / TABLE).write_text("building_id\nB001\n")
    else:
        (project / FOLDER / "manifest.json").write_text("{}")
    with pytest.raises(LookupError if change == "grants" else ValueError):
        discover_energy(project)
