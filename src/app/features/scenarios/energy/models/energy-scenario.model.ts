export type EnergyIssueId = 'hvac' | 'lighting' | 'carbon';
export type EnergyOperationId =
  | 'hvac-schedule'
  | 'hvac-setpoint'
  | 'lighting-occupancy'
  | 'lighting-off-hours'
  | 'solar-share'
  | 'load-shifting';

export interface EnergySystemBaseline {
  id: 'hvac' | 'lighting' | 'equipment' | 'other';
  label: string;
  dailyKwh: number;
}

export interface EnergyBaseline {
  buildingName: string;
  buildingId: string;
  floorAreaM2: number;
  floors: number;
  occupancy: number;
  occupancyCapacity: number;
  dailyConsumptionKwh: number;
  renewableShare: number;
  gridEmissionFactor: number;
  electricityTariffVnd: number;
  netZeroTargetYear: number;
  netZeroTargetReduction: number;
  baselineYear: number;
  systems: EnergySystemBaseline[];
}

export interface EnergyIssue {
  id: EnergyIssueId;
  title: string;
  severity: 'high' | 'medium';
  description: string;
  impact: string;
  affectedSystem: string;
  recommendedOperations: EnergyOperationId[];
}

export interface EnergyOperation {
  id: EnergyOperationId;
  issueId: EnergyIssueId;
  title: string;
  description: string;
  energySavingRate?: number;
  renewableShareAfter?: number;
  emissionFactorAfter?: number;
}

export interface EnergyResult {
  totalKwh: number;
  hvacKwh: number;
  lightingKwh: number;
  equipmentKwh: number;
  otherKwh: number;
  renewableKwh: number;
  gridKwh: number;
  co2Kg: number;
  costVnd: number;
  energySavedKwh: number;
  co2ReducedKg: number;
  costSavedVnd: number;
  renewableShare: number;
  carbonReductionPercent: number;
  netZeroProgressPercent: number;
  targetEmissionsKg: number;
}
