"""Independent daily rankings. A high total does not establish a change over time."""

from dataclasses import dataclass
from decimal import Decimal

from geospatial_ai.schemas.energy import DailyEnergy, EnergyRules, Level, LevelFilter, Metric, Thresholds

UNITS: dict[Metric, str] = {"energy_kwh_day": "kWh/day", "co2_kg_day": "kg CO₂/day"}


@dataclass(frozen=True)
class Finding:
    reading: DailyEnergy
    metric: Metric
    rank: int
    level: Level
    threshold: Decimal

    @property
    def value(self) -> Decimal:
        return getattr(self.reading, self.metric)

    @property
    def reason(self) -> str:
        """Display the comparison with its unit, including exact equality."""
        delta = self.value - self.threshold
        reference = "high" if self.level == "high" else "warning"
        unit = UNITS[self.metric]
        if not delta:
            return f"At the {reference} threshold of {self.threshold:,.2f} {unit}."
        direction = "above" if delta > 0 else "below"
        return (f"{abs(delta):,.2f} {unit} {direction} the {reference} threshold "
                f"of {self.threshold:,.2f} {unit}.")


@dataclass(frozen=True)
class Ranking:
    metric: Metric
    thresholds: Thresholds
    items: tuple[Finding, ...]

    def select(self, level: LevelFilter = "all", *, top: int | None = None) -> tuple[Finding, ...]:
        """Filter without renumbering. A cut at a tied value includes the entire tie."""
        if level not in ("all", "alerts", "normal", "warning", "high"):
            raise ValueError("Unknown alert filter.")
        if top is not None and (type(top) is not int or top < 1):
            raise ValueError("Use a positive integer limit.")
        selected = tuple(item for item in self.items if level == "all" or item.level == level
                         or (level == "alerts" and item.level != "normal"))
        if top is None or len(selected) <= top:
            return selected
        last_rank = selected[top - 1].rank
        return tuple(item for item in selected if item.rank <= last_rank)


def _rank(rows: list[DailyEnergy], metric: Metric, limits: Thresholds) -> Ranking:
    ordered = sorted(rows, key=lambda row: (-getattr(row, metric), row.building_id))
    findings = []
    previous = None
    rank = 0
    for position, row in enumerate(ordered, start=1):
        value = getattr(row, metric)
        if value != previous:
            rank = position
            previous = value
        level: Level = "normal"
        if value >= limits.high_from:
            level = "high"
        elif value >= limits.warning_from:
            level = "warning"
        threshold = limits.high_from if level == "high" else limits.warning_from
        findings.append(Finding(row, metric, rank, level, threshold))
    return Ranking(metric, limits, tuple(findings))


def rank_buildings(rows: list[DailyEnergy], rules: EnergyRules, *,
                   building_ids: set[str] | None = None) -> dict[Metric, Ranking]:
    """Rank within the GIS scope before applying any display filter."""
    if not rows:
        raise ValueError("The daily source table is empty.")
    ids = {row.building_id for row in rows}
    if len(ids) != len(rows) or len({row.day_local for row in rows}) != 1:
        raise ValueError("Expected one daily total per building for a single date.")
    if building_ids is not None:
        if not building_ids <= ids:
            raise ValueError("The selected buildings do not match the daily snapshot.")
        rows = [row for row in rows if row.building_id in building_ids]
    return {
        "energy_kwh_day": _rank(rows, "energy_kwh_day", rules.energy_kwh_day),
        "co2_kg_day": _rank(rows, "co2_kg_day", rules.co2_kg_day),
    }
