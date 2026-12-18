# Energy & Carbon Management Scenario

This feature adds a self-contained, deterministic Energy & Carbon demo for TMA Tower.

## Workflow

1. Current state: building KPIs, end-use breakdown and an illustrative 24-hour load profile.
2. Issue detection: HVAC overconsumption, unnecessary lighting and grid-carbon dependency.
3. Impact analysis: issue context and affected system.
4. Operation planning: choose one or more recommended actions for the selected issue.
5. Execution: calculate a new modeled operating state from the immutable baseline.
6. Results: compare electricity, CO2, renewable share and modeled cost before/after.

## Data and assumptions

`services/energy-scenario.service.ts` contains the baseline, issues, operation definitions and calculation engine. All values are synthetic demo assumptions; they are not TMA meter readings or verified building facts.

- Electricity is expressed in kWh/day.
- Grid emission factor is expressed in kgCO2e/kWh.
- Renewable share is modeled as a fraction of total electricity.
- The demo tariff is a flat illustrative VND/kWh rate, not a utility tariff quote.
- Energy-saving operation rates are applied to their corresponding end-use baseline. Multiple actions for the same end-use are additive and capped to avoid unrealistic reductions.
- Renewable share and grid emission-factor operations change modeled emissions without changing total electricity demand.

## Extension points

Replace `TMA_ENERGY_BASELINE` with a repository-backed data adapter when metering/BMS data becomes available. Keep the `EnergyResult` contract and UI independent of the source. A production implementation should add time-series meter data, floor/zone mapping, tariff periods, renewable energy certificates/accounting rules, reporting boundaries and auditable operation constraints.
