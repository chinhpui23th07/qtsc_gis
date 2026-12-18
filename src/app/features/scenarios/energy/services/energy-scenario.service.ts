import { Injectable, computed, signal } from '@angular/core';
import type {
  EnergyBaseline,
  EnergyIssue,
  EnergyIssueId,
  EnergyOperation,
  EnergyOperationId,
  EnergyResult,
} from '../models/energy-scenario.model';

/** All values are deterministic demonstration data, not live TMA building telemetry. */
export const TMA_ENERGY_BASELINE: EnergyBaseline = {
  buildingName: 'TMA Tower',
  buildingId: 'TMA-TOWER',
  floorAreaM2: 18500,
  floors: 12,
  occupancy: 186,
  occupancyCapacity: 240,
  dailyConsumptionKwh: 12500,
  renewableShare: 0.12,
  gridEmissionFactor: 0.42,
  electricityTariffVnd: 2800,
  netZeroTargetYear: 2050,
  netZeroTargetReduction: 0.9,
  baselineYear: 2026,
  systems: [
    { id: 'hvac', label: 'HVAC', dailyKwh: 8125 },
    { id: 'lighting', label: 'Lighting', dailyKwh: 1875 },
    { id: 'equipment', label: 'Equipment', dailyKwh: 1875 },
    { id: 'other', label: 'Other', dailyKwh: 625 },
  ],
};

export const ENERGY_ISSUES: EnergyIssue[] = [
  {
    id: 'hvac',
    title: 'HVAC energy overconsumption',
    severity: 'high',
    description:
      'HVAC demand is disproportionately high compared with the illustrative building occupancy profile.',
    impact: 'Higher electricity demand, operating cost and indirect grid-related emissions.',
    affectedSystem: 'HVAC · Building-wide',
    recommendedOperations: ['hvac-schedule', 'hvac-setpoint'],
  },
  {
    id: 'lighting',
    title: 'Unnecessary lighting usage',
    severity: 'medium',
    description:
      'Lighting remains active in zones assumed to be unoccupied or outside normal operating hours.',
    impact: 'Avoidable electricity consumption and additional cooling load.',
    affectedSystem: 'Lighting · Shared zones',
    recommendedOperations: ['lighting-occupancy', 'lighting-off-hours'],
  },
  {
    id: 'carbon',
    title: 'High grid-carbon dependency',
    severity: 'medium',
    description:
      'The demonstration baseline assumes a relatively small renewable electricity contribution.',
    impact: 'A larger share of electricity demand is associated with grid emission factors.',
    affectedSystem: 'Energy supply · Building-wide',
    recommendedOperations: ['solar-share', 'load-shifting'],
  },
];

export const ENERGY_OPERATIONS: EnergyOperation[] = [
  {
    id: 'hvac-schedule',
    issueId: 'hvac',
    title: 'Optimize HVAC schedule',
    description: 'Reduce HVAC runtime during low-occupancy and non-operating periods.',
    energySavingRate: 0.12,
  },
  {
    id: 'hvac-setpoint',
    issueId: 'hvac',
    title: 'Optimize cooling setpoint',
    description: 'Apply a more efficient cooling setpoint while respecting comfort constraints.',
    energySavingRate: 0.08,
  },
  {
    id: 'lighting-occupancy',
    issueId: 'lighting',
    title: 'Enable occupancy-based lighting',
    description: 'Dim or switch off lighting in zones without detected occupancy.',
    energySavingRate: 0.2,
  },
  {
    id: 'lighting-off-hours',
    issueId: 'lighting',
    title: 'Apply after-hours shutdown',
    description: 'Automatically switch off non-essential lighting after operating hours.',
    energySavingRate: 0.15,
  },
  {
    id: 'solar-share',
    issueId: 'carbon',
    title: 'Increase renewable electricity share',
    description:
      'Model a higher renewable contribution through onsite solar or verified renewable procurement.',
    renewableShareAfter: 0.22,
  },
  {
    id: 'load-shifting',
    issueId: 'carbon',
    title: 'Shift flexible loads to lower-carbon periods',
    description:
      'Model flexible demand moving to periods with a lower effective grid emission factor.',
    emissionFactorAfter: 0.36,
  },
];

@Injectable({ providedIn: 'root' })
export class EnergyScenarioService {
  readonly baseline = TMA_ENERGY_BASELINE;
  readonly issues = ENERGY_ISSUES;
  readonly operations = ENERGY_OPERATIONS;
  readonly phase = signal<'overview' | 'issue' | 'impact' | 'operations' | 'executing' | 'results'>(
    'overview',
  );
  readonly selectedIssueId = signal<EnergyIssueId>('hvac');
  readonly selectedOperations = signal<EnergyOperationId[]>(['hvac-schedule', 'hvac-setpoint']);
  readonly hasExecuted = signal(false);
  readonly isPlaying = signal(false);
  readonly result = signal<EnergyResult>(this.calculate([]));

  readonly selectedIssue = computed(() =>
    this.issues.find((issue) => issue.id === this.selectedIssueId())!,
  );
  readonly selectedOperationDetails = computed(() =>
    this.operations.filter((operation) => this.selectedOperations().includes(operation.id)),
  );
  readonly baselineResult = this.calculate([]);
  readonly energySavingPercent = computed(
    () => (this.result().energySavedKwh / this.baseline.dailyConsumptionKwh) * 100,
  );

  selectIssue(id: EnergyIssueId): void {
    this.selectedIssueId.set(id);
    this.selectedOperations.set(this.selectedIssue().recommendedOperations);
    this.phase.set('issue');
  }

  toggleOperation(id: EnergyOperationId): void {
    this.selectedOperations.update((selected) =>
      selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id],
    );
    this.hasExecuted.set(false);
  }

  selectRecommendedOperations(): void {
    this.selectedOperations.set(this.selectedIssue().recommendedOperations);
    this.hasExecuted.set(false);
  }

  setPhase(phase: 'overview' | 'issue' | 'impact' | 'operations' | 'results'): void {
    this.phase.set(phase);
  }

  execute(): void {
    this.phase.set('executing');
    this.result.set(this.calculate(this.selectedOperations()));
    this.hasExecuted.set(true);
    this.phase.set('results');
  }

  replay(): void {
    this.hasExecuted.set(false);
    this.result.set(this.calculate([]));
    this.selectedOperations.set(this.selectedIssue().recommendedOperations);
    this.phase.set('operations');
  }

  reset(): void {
    this.phase.set('overview');
    this.selectedIssueId.set('hvac');
    this.selectedOperations.set(['hvac-schedule', 'hvac-setpoint']);
    this.result.set(this.calculate([]));
    this.hasExecuted.set(false);
    this.isPlaying.set(false);
  }

  formatVnd(value: number): string {
    return (
      new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(Math.round(value)) +
      ' VND'
    );
  }

  private calculate(operationIds: EnergyOperationId[]): EnergyResult {
    const baseline = this.baseline;
    const chosen = this.operations.filter((operation) => operationIds.includes(operation.id));
    const hvacRate = chosen
      .filter((item) => item.issueId === 'hvac')
      .reduce((sum, item) => sum + (item.energySavingRate ?? 0), 0);
    const lightingRate = chosen
      .filter((item) => item.issueId === 'lighting')
      .reduce((sum, item) => sum + (item.energySavingRate ?? 0), 0);
    const hvacKwh =
      baseline.systems.find((item) => item.id === 'hvac')!.dailyKwh * (1 - Math.min(hvacRate, 0.4));
    const lightingKwh =
      baseline.systems.find((item) => item.id === 'lighting')!.dailyKwh *
      (1 - Math.min(lightingRate, 0.5));
    const equipmentKwh = baseline.systems.find((item) => item.id === 'equipment')!.dailyKwh;
    const otherKwh = baseline.systems.find((item) => item.id === 'other')!.dailyKwh;
    const totalKwh = hvacKwh + lightingKwh + equipmentKwh + otherKwh;
    const renewableShare = chosen.reduce(
      (share, item) =>
        item.renewableShareAfter ? Math.max(share, item.renewableShareAfter) : share,
      baseline.renewableShare,
    );
    const emissionFactor = chosen.reduce(
      (factor, item) =>
        item.emissionFactorAfter ? Math.min(factor, item.emissionFactorAfter) : factor,
      baseline.gridEmissionFactor,
    );
    const renewableKwh = totalKwh * renewableShare;
    const gridKwh = totalKwh - renewableKwh;
    const co2Kg = gridKwh * emissionFactor;
    const baselineCo2 =
      baseline.dailyConsumptionKwh * (1 - baseline.renewableShare) * baseline.gridEmissionFactor;
    const costVnd = totalKwh * baseline.electricityTariffVnd;
    const baselineCost = baseline.dailyConsumptionKwh * baseline.electricityTariffVnd;
    return {
      totalKwh,
      hvacKwh,
      lightingKwh,
      equipmentKwh,
      otherKwh,
      renewableKwh,
      gridKwh,
      co2Kg,
      costVnd,
      energySavedKwh: baseline.dailyConsumptionKwh - totalKwh,
      co2ReducedKg: baselineCo2 - co2Kg,
      costSavedVnd: baselineCost - costVnd,
      renewableShare,
      carbonReductionPercent: baselineCo2 > 0 ? ((baselineCo2 - co2Kg) / baselineCo2) * 100 : 0,
      netZeroProgressPercent:
        baselineCo2 > 0
          ? Math.min(
              100,
              Math.max(
                0,
                ((baselineCo2 - co2Kg) / baselineCo2 / baseline.netZeroTargetReduction) * 100,
              ),
            )
          : 0,
      targetEmissionsKg: baselineCo2 * (1 - baseline.netZeroTargetReduction),
    };
  }
}
