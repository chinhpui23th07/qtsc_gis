import type { Assumption } from '@features/fire-scenario/fire-scenario.model';

/** public/fire-sim/qtsc1-evacuation.json, written by simulation/build_evacuation.py. Metres in the QTSC1 model frame. */
export type Segment = [x0: number, y0: number, x1: number, y1: number];

export interface EvacCore {
  id: 'W' | 'E' | 'LIFT';
  bbox: Segment;
  door: [x: number, y: number];
}

export interface EvacFloor {
  id: string;
  label: string;
  outline: Segment[];
  walls: Segment[];
  cores: EvacCore[];
  exits?: { id: string; x: number; y: number }[];
  occupants: number;
}

/** [floorIndex, x, y, stair ('W' | 'E' | ''), startS, doorS, leaveS, outS, trapped (0 | 1), trapS] */
export type PersonRow = [
  floor: number, x: number, y: number, stair: string, startS: number,
  doorS: number | null, leaveS: number | null, outS: number | null, trapped: number, trapS: number | null,
];

export interface EvacuationData {
  version: 1;
  meta: { generatedAt: string; assumptions: Assumption[]; totals: { people: number; trappedPeak: number; allOutS: number | null } };
  floors: EvacFloor[];
  stairs: { id: 'W' | 'E'; smokeFrom: Record<string, number | null> }[];
  people: PersonRow[];
}

export type PersonState = 'waiting' | 'walking' | 'queued' | 'trapped';
