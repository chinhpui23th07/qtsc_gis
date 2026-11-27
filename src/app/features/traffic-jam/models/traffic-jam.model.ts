export type JamCoordinate = readonly [lon: number, lat: number];

/** `jam` block of the live SUMO snapshot (simulation/traffic_jam.py). */
export interface JamState {
  rush: number;
  /** Cars re-plan every 15 s with current travel times. */
  smart: boolean;
  reroutes: number;
  congested: readonly (readonly [edge: string, speedRatio: number, halting: number, line: readonly JamCoordinate[]])[];
  blocked: readonly (readonly [edge: string, line: readonly JamCoordinate[]])[];
}

/** Answer to a fastest-route request. Times are SUMO estimates for a car, in seconds. */
export type JamRoute =
  | {
      id: number;
      ok: true;
      /** Building name when the destination click was on a building. */
      destination: string | null;
      fastest: JamCoordinate[];
      fastestSeconds: number;
      fastestMeters: number;
      usual: JamCoordinate[];
      usualFreeSeconds: number;
      usualNowSeconds: number;
      avoided: string[];
    }
  | { id: number; ok: false; error: string };

/** Gate-to-building trips. meanSeconds counts unfinished trips with their age so far. */
export interface BuildingTripStats {
  buildings: number;
  arrived: number;
  enRoute: number;
  meanSeconds: number | null;
}

export interface JamSnapshot {
  jam?: JamState;
  trips?: BuildingTripStats;
  route?: JamRoute | null;
}

export type JamPickMode = 'idle' | 'block' | 'route-from' | 'route-to';
