import type { SignalHead, Vehicle } from '@features/traffic/services/traffic-snapshot';
import type { FireScenario, FloorState, RecordedTraffic, ScenarioFloor } from './fire-scenario.model';

export function floorStateAt(floor: ScenarioFloor, t: number): FloorState {
  let state: FloorState = 'normal';
  for (const [time, next] of floor.changes) {
    if (time > t) break;
    state = next;
  }
  return state;
}

export function isBurning(state: FloorState): boolean {
  return state === 'ignited' || state === 'developed' || state === 'fully_involved';
}

/** Index of the snapshot at or before t (snapshots are evenly spaced by `dt`), and the fraction towards the next. */
function locate(traffic: RecordedTraffic, t: number): { index: number; fraction: number } {
  const { snapshots, dt } = traffic;
  const position = Math.max(0, Math.min(snapshots.length - 1, (t - snapshots[0].time) / dt));
  const index = Math.floor(position);
  return { index, fraction: position - index };
}

/** Vehicles at scenario time t: position linear, heading along the shorter turn, between the two snapshots around t. */
export function trafficAt(traffic: RecordedTraffic, t: number): Vehicle[] {
  const { index, fraction } = locate(traffic, t);
  const current = traffic.snapshots[index].vehicles;
  const next = traffic.snapshots[index + 1]?.vehicles;
  if (!next || fraction === 0) return current;
  const before = new Map(current.map((v) => [v[0], v]));
  return next.map((v) => {
    const start = before.get(v[0]);
    if (!start) return v;
    const turn = ((v[4] - start[4] + 540) % 360) - 180;
    return [
      v[0], v[1],
      start[2] + (v[2] - start[2]) * fraction,
      start[3] + (v[3] - start[3]) * fraction,
      (start[4] + turn * fraction + 360) % 360,
    ];
  });
}

export function signalsAt(traffic: RecordedTraffic, t: number): SignalHead[] {
  const states = traffic.snapshots[locate(traffic, t).index].signals;
  return traffic.signalHeads.map((head, i) => [...head, states[i]] as SignalHead);
}

/** Seconds until the truck arrives, or null once it is there. */
export function countdown(scenario: FireScenario, t: number): number | null {
  const left = scenario.truck.arrivalS - t;
  return left > 0 ? left : null;
}

export function parseScenario(json: unknown): FireScenario {
  const data = json as Partial<FireScenario> | null;
  if (!data || data.version !== 1 || !Array.isArray(data.floors) || !data.truck || !Array.isArray(data.events)) {
    throw new Error('Invalid fire scenario');
  }
  return data as FireScenario;
}

/** The fire truck at scenario time t, or null while it is not on the map yet. */
export function truckAt(traffic: RecordedTraffic, t: number): Vehicle | null {
  return trafficAt(traffic, t).find((v) => v[1] === 'fire_truck') ?? null;
}
