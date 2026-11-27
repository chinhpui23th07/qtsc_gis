import type { Reading } from '../telemetry/reading.model.js';
import type { Building, FunctionGroup } from '../buildings/building.model.js';

/** Share of capacity present at each hour 0..23 on a weekday. */
const DAY_CURVE: Record<FunctionGroup, number[]> = {
  //          0    1    2    3    4    5    6    7    8    9   10   11   12   13   14   15   16   17   18   19   20   21   22   23
  office:    [.02, .02, .02, .02, .02, .03, .08, .35, .75, .90, .92, .90, .70, .85, .92, .90, .85, .65, .30, .12, .06, .04, .03, .02],
  education: [.00, .00, .00, .00, .00, .01, .10, .70, .90, .90, .90, .85, .50, .80, .90, .85, .70, .40, .25, .20, .10, .02, .00, .00],
  residential:[.85, .90, .90, .90, .90, .85, .70, .45, .30, .25, .25, .25, .30, .25, .25, .30, .40, .60, .75, .85, .90, .90, .88, .85],
  restaurant:[.00, .00, .00, .00, .00, .00, .05, .15, .20, .15, .30, .80, .95, .60, .20, .15, .20, .50, .85, .90, .70, .40, .10, .02],
  exhibition:[.00, .00, .00, .00, .00, .00, .00, .05, .30, .60, .70, .70, .60, .65, .70, .70, .60, .30, .05, .00, .00, .00, .00, .00],
};
const WEEKEND_FACTOR: Record<FunctionGroup, number> = {
  office: 0.15, education: 0.1, residential: 1.05, restaurant: 1.2, exhibition: 1.3,
};

const VN_OFFSET_MS = 7 * 3600 * 1000; // Vietnam is UTC+7 all year

export function vnClock(now: Date): { hour: number; weekend: boolean } {
  const local = new Date(now.getTime() + VN_OFFSET_MS);
  const day = local.getUTCDay();
  return { hour: local.getUTCHours() + local.getUTCMinutes() / 60, weekend: day === 0 || day === 6 };
}

/** Ho Chi Minh City: about 26 °C before dawn, about 34 °C at 14:00-15:00. */
export function outdoorTempC(hour: number): number {
  return 30 + 4 * Math.sin(((hour - 9) / 24) * 2 * Math.PI);
}

/** Outdoor PM2.5 peaks with rush hours. */
export function outdoorPm25(hour: number): number {
  const rush = Math.exp(-((hour - 8) ** 2) / 2) + Math.exp(-((hour - 18) ** 2) / 2);
  return 18 + 22 * rush;
}

export function occupancyFraction(group: FunctionGroup, hour: number, weekend: boolean): number {
  const curve = DAY_CURVE[group];
  const h = Math.floor(hour) % 24;
  const t = hour - Math.floor(hour);
  const value = curve[h] * (1 - t) + curve[(h + 1) % 24] * t; // smooth between hours
  return Math.min(1, value * (weekend ? WEEKEND_FACTOR[group] : 1));
}

/** Everything that carries over from one tick to the next for one building. */
export interface BuildingState {
  energyKwhTotal: number;
  spikeUntil: number; // epoch ms, energy spike fault
  offlineUntil: number; // epoch ms, gateway lost
  fireStatus: 'normal' | 'fault';
  fireUntil: number;
}

export function initialState(building: Building, rng: () => number): BuildingState {
  // Pretend the meter has been running for 1 to 5 years.
  const hours = (1 + rng() * 4) * 365 * 24;
  return {
    energyKwhTotal: Math.round(building.ratedPowerKw * 0.45 * hours),
    spikeUntil: 0,
    offlineUntil: 0,
    fireStatus: 'normal',
    fireUntil: 0,
  };
}

/**
 * Odds per tick (10 s) per building. Across 31 buildings: about 10 offline and 10 spikes a day, a panel fault every 9 h.
 * There is no random fire: only the fire scenario heats a detector (see fire-heat.ts).
 */
export const FAULT_ODDS = { offline: 0.00004, spike: 0.00004, fireFault: 0.00001 };

const noise = (rng: () => number, size: number) => (rng() * 2 - 1) * size;
const round = (value: number, digits = 1) => Number(value.toFixed(digits));

/**
 * Advances one building by `dtSec` and returns the readings its devices send now.
 * Pure apart from mutating `state`: same inputs and rng give the same output, which is what the tests rely on.
 */
export function step(
  building: Building,
  state: BuildingState,
  now: Date,
  dtSec: number,
  rng: () => number,
  send: { env: boolean; fire: boolean },
  heatOverrideC?: number,
): Reading[] {
  const t = now.getTime();
  const ts = now.toISOString();
  const id = building.id;

  // Random faults start here and end by themselves.
  if (t >= state.offlineUntil && rng() < FAULT_ODDS.offline) state.offlineUntil = t + (2 + rng() * 8) * 60_000;
  if (t >= state.spikeUntil && rng() < FAULT_ODDS.spike) state.spikeUntil = t + 5 * 60_000;
  if (state.fireStatus !== 'normal' && t >= state.fireUntil) state.fireStatus = 'normal';
  if (state.fireStatus === 'normal' && rng() < FAULT_ODDS.fireFault) [state.fireStatus, state.fireUntil] = ['fault', t + 30 * 60_000];

  const { hour, weekend } = vnClock(now);
  const occ = Math.max(0, occupancyFraction(building.group, hour, weekend) * (1 + noise(rng, 0.05)));
  const outdoor = outdoorTempC(hour);
  // Cooling works harder when it is hot outside, and idles when the building is empty.
  const cooling = Math.min(1, Math.max(0, (outdoor - 24) / 10)) * (occ > 0.05 ? 1 : 0.3);
  const spike = t < state.spikeUntil ? 1.8 : 1;
  const roomC = 24.5 + (outdoor - 24) * 0.08 + occ * 0.8;
  const powerKw = building.ratedPowerKw * (0.2 + 0.45 * occ + 0.35 * cooling) * spike * (1 + noise(rng, 0.03));

  // The meter keeps counting while the gateway is offline; only the messages are lost.
  state.energyKwhTotal += (powerKw * dtSec) / 3600;
  if (t < state.offlineUntil) return [];

  const readings: Reading[] = [
    { deviceId: `M-${id}`, buildingId: id, type: 'meter', ts,
      metrics: { power_kw: round(powerKw), energy_kwh_total: round(state.energyKwhTotal, 2) } },
    { deviceId: `P-${id}`, buildingId: id, type: 'people', ts,
      metrics: { occupancy_count: Math.round(occ * building.capacity) } },
  ];
  if (send.env) {
    readings.push({ deviceId: `E-${id}`, buildingId: id, type: 'env', ts, metrics: {
      temperature_c: round(roomC + noise(rng, 0.3)),
      humidity_pct: round(58 + noise(rng, 5)),
      co2_ppm: Math.round(420 + 550 * occ + noise(rng, 30)),
      pm25_ugm3: round(outdoorPm25(hour) * 0.5 + noise(rng, 2)),
    } });
  }
  if (send.fire || state.fireStatus !== 'normal' || heatOverrideC !== undefined) {
    readings.push({ deviceId: `F-${id}`, buildingId: id, type: 'fire', ts, metrics: {
      heat_c: round(heatOverrideC ?? roomC + noise(rng, 0.3)),
      fire_status: state.fireStatus,
    } });
  }
  return readings;
}

/** Small seeded random generator (mulberry32), so tests and replays are repeatable. */
export function seededRng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let x = Math.imul(a ^ (a >>> 15), a | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 2 ** 32;
  };
}
