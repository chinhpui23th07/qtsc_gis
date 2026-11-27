import type { Crosswalk, Vehicle } from '@features/traffic/services/traffic-snapshot';

/** Files written by simulation/build_fire_scenario.py and simulation/record_fire_scenario.py. */
export type FloorState = 'normal' | 'smoke' | 'ignited' | 'developed' | 'fully_involved' | 'extinguishing' | 'out';

export interface ScenarioFloor {
  id: string;
  label: string;
  use: string;
  /** Bottom and top (m) in the QTSC1 model frame; add QTSC1_BASE_Z for absolute height. */
  z: [number, number];
  fireLoad: number;
  changes: [t: number, state: FloorState][];
}

export interface ScenarioEvent {
  t: number;
  kind: string;
  text: string;
}

export interface Assumption {
  key: string;
  value: number;
  unit: string;
  note: string;
}

export interface FireScenario {
  version: 1;
  meta: {
    buildingId: string;
    ignitionFloor: string;
    generatedAt: string;
    ring: [lon: number, lat: number][];
    assumptions: Assumption[];
  };
  floors: ScenarioFloor[];
  truck: {
    dispatchS: number;
    atGateS: number;
    arrivalS: number;
    attackS: number;
    extinguishS: number;
    endS: number;
    usualRouteS: number;
    truckRouteS: number;
    detour: boolean;
  };
  events: ScenarioEvent[];
  trafficUrl: string;
}

export interface RecordedSnapshot {
  time: number;
  vehicles: Vehicle[];
  /** One SUMO state char per entry of `signalHeads`. */
  signals: string;
}

export interface RecordedTraffic {
  version: 1;
  dt: number;
  crosswalks: Crosswalk[];
  signalHeads: [id: string, lon: number, lat: number, heading: number, kind: 'vehicle' | 'pedestrian'][];
  snapshots: RecordedSnapshot[];
}
