"""B08.2 checks for daily alert semantics, stable ranks and presentation."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from geospatial_ai.insights.energy import rank_buildings
from geospatial_ai.schemas.energy import DailyEnergy, EnergyRules, Thresholds

RULES = EnergyRules(
    version="fixture",
    energy_kwh_day=Thresholds(warning_from=100, high_from=200),
    co2_kg_day=Thresholds(warning_from=30, high_from=60),
)


def reading(code, kwh, renewable=0, day="2026-12-15"):
    grid = Decimal(str(kwh)) * (100 - renewable) / 100
    return DailyEnergy(building_id=code, day_local=day, status="simulated",
                       energy_kwh_day=kwh, renewable_percent=renewable, grid_kwh_day=grid,
                       grid_kg_co2_per_kwh="0.5", co2_kg_day=grid / 2)


def test_rankings_do_not_use_the_same_order_or_thresholds():
    rows = [reading("B001", 260, 90), reading("B002", 180), reading("B003", 80)]
    result = rank_buildings(rows, RULES)
    energy, carbon = result["energy_kwh_day"], result["co2_kg_day"]
    assert [(f.reading.building_id, f.level) for f in energy.items] == [
        ("B001", "high"), ("B002", "warning"), ("B003", "normal")]
    assert [(f.reading.building_id, f.level) for f in carbon.items] == [
        ("B002", "high"), ("B003", "warning"), ("B001", "normal")]
    assert energy.items[0].reason == "60.00 kWh/day above the high threshold of 200.00 kWh/day."
    assert carbon.items[-1].reason == "17.00 kg CO₂/day below the warning threshold of 30.00 kg CO₂/day."
    assert carbon.items[-1].reading.status == "simulated"
    assert all("simulated" not in f.reason.lower() for group in result.values() for f in group.items)


@pytest.mark.parametrize("metric,amount,level,threshold", [
    ("energy_kwh_day", "99.98", "normal", 100),
    ("energy_kwh_day", "100", "warning", 100),
    ("energy_kwh_day", "199.98", "warning", 100),
    ("energy_kwh_day", "200", "high", 200),
    ("co2_kg_day", "59.98", "normal", 30),
    ("co2_kg_day", "60", "warning", 30),
    ("co2_kg_day", "119.98", "warning", 30),
    ("co2_kg_day", "120", "high", 60),
])
def test_inclusive_boundaries(metric, amount, level, threshold):
    item, = rank_buildings([reading("B001", amount)], RULES)[metric].items
    assert (item.level, item.threshold) == (level, threshold)
    if item.value == threshold:
        assert item.reason.startswith("At the " + level + " threshold")


def test_ties_filter_and_limit_preserve_original_rank():
    rows = [reading("B004", 20), reading("B003", 160), reading("B002", 160), reading("B001", 210)]
    ranking = rank_buildings(rows, RULES)["energy_kwh_day"]
    assert rank_buildings(rows[::-1], RULES)["energy_kwh_day"] == ranking
    assert [item.rank for item in ranking.items] == [1, 2, 2, 4]
    assert [item.reading.building_id for item in ranking.select(top=2)] == ["B001", "B002", "B003"]
    assert ranking.select("warning", top=1) == ranking.items[1:3]
    assert ranking.select("alerts") == ranking.items[:3]
    assert ranking.select("normal")[0].rank == 4
    assert ranking.select("high") == ranking.items[:1]


def test_scoped_rank_and_empty_selection_are_distinct_from_missing_data():
    rows = [reading("B001", 220), reading("B002", 80)]
    scoped = rank_buildings(rows, RULES, building_ids={"B002"})["energy_kwh_day"]
    assert scoped.items[0].rank == 1 and scoped.select("alerts") == ()
    assert rank_buildings(rows, RULES, building_ids=set())["co2_kg_day"].items == ()
    with pytest.raises(ValueError, match="do not match"):
        rank_buildings(rows, RULES, building_ids={"B002", "B999"})
    with pytest.raises(ValueError, match="empty"):
        rank_buildings([], RULES)


def test_no_duplicate_or_mixed_days():
    a = reading("B001", 250)
    with pytest.raises(ValueError):
        rank_buildings([a, a], RULES)
    with pytest.raises(ValueError):
        rank_buildings([a, reading("B002", 240, day="2026-12-16")], RULES)


@pytest.mark.parametrize("warning,high", [(0, 1), (-1, 5), (8, 8), (20, 15),
                                          ("NaN", 3), (1, "Infinity"), ("1.001", 2)])
def test_invalid_thresholds(warning, high):
    with pytest.raises(ValidationError):
        Thresholds(warning_from=warning, high_from=high)


def test_filters_reject_invalid_arguments():
    group = rank_buildings([reading("B001", 80)], RULES)["energy_kwh_day"]
    for invalid in (0, -1, False, 1.5):
        with pytest.raises(ValueError):
            group.select(top=invalid)
    with pytest.raises(ValueError):
        group.select("anomaly")
