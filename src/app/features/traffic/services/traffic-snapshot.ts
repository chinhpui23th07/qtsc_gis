export type LngLat = readonly [longitude: number, latitude: number];

export type Vehicle = readonly [id: string, kind: string, lon: number, lat: number, heading: number];
export type SignalHead = readonly [
  id: string, lon: number, lat: number, heading: number, kind: 'vehicle' | 'pedestrian', state: string,
];
export type Crosswalk = readonly [id: string, line: readonly LngLat[], width: number];

export interface TrafficSnapshot {
  time: number;
  vehicles: Vehicle[];
  signals?: SignalHead[];
  crosswalks?: Crosswalk[];
}

/** Where snapshots come from: the live SSE stream (EventSource) or a recorded replay. */
export interface SnapshotSource {
  onmessage: ((event: MessageEvent<string>) => void) | null;
  close(): void;
}
