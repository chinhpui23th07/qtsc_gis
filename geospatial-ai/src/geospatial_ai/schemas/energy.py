"""Daily building totals and inclusive alert thresholds for B08."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ._base import Contract, Text

Metric = Literal["energy_kwh_day", "co2_kg_day"]
Level = Literal["normal", "warning", "high"]
LevelFilter = Literal["all", "alerts", "normal", "warning", "high"]
DailyValue = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class DailyEnergy(Contract, frozen=True):
    building_id: str = Field(pattern=r"^B[0-9]{3}$")
    day_local: date
    status: Literal["simulated"]
    energy_kwh_day: DailyValue
    renewable_percent: int = Field(ge=0, le=100)
    grid_kwh_day: DailyValue
    grid_kg_co2_per_kwh: Decimal = Field(gt=0, max_digits=10, decimal_places=4)
    co2_kg_day: DailyValue


class Thresholds(Contract, frozen=True):
    warning_from: DailyValue
    high_from: DailyValue

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if not 0 < self.warning_from < self.high_from:
            raise ValueError("Thresholds must be positive with warning below high.")
        return self


class EnergyRules(Contract, frozen=True):
    version: Text
    energy_kwh_day: Thresholds
    co2_kg_day: Thresholds
