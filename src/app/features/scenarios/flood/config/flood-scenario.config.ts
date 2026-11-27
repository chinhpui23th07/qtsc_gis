/**
 * QTSC Rain -> Flood demo. Positions are illustrative WGS84 coordinates.
 * The elevation mode matters: many QTSC roads / 3D layers are above ground.
 */
export interface FloodLocation {
  id: string;
  label: string;
  longitude: number;
  latitude: number;
  widthMeters: number;
  depthMeters: number;
  headingDegrees: number;
  /** Target flood depth for the DEMO only, NOT derived from GLB height or sensors. */
  simulatedDepthMeters: number;
}

export const FLOOD_SCENARIO_CONFIG = {
  /** Merge 2026-11-27: off, the FDS fire panel and the planned fire-spread scenario own the QTSC1 fire.
   * true brings back the team's building fire + fire truck stages after the flood. */
  includeBuildingFireAndTruck: false,
  /** Rain must run first: wait five seconds to show the first GLB. */
  rainBeforeFloodMs: 15000,
  floodStepMs: 4000,
  /** This is the symbol's vertical size; it does not model measured water depth. */
  waterHeightMeters: 0.45,
  /** Move the water slightly above the target 3D surface to avoid Z-fighting. */
  groundOffsetMeters: 0.45,
  /** 'relative-to-scene' is useful when elevated roads / 3D layers hide water.
   * Switch back to 'relative-to-ground' when you have surveyed road elevations.
   * Note: relative-to-scene may place water on TOP of a building at the same XY.
   */
  elevationMode: 'relative-to-scene' as 'relative-to-scene' | 'relative-to-ground',
  /** This is a REAL binary file. Put it in public/models/flood/. */
  modelPath: 'models/flood/flood-water.glb',
  /** Automatically move camera to the first flood area once rain delay finishes. */
  autoFocusFirstFlood: true,
  focusScale: 1600,
  locations: [
    {
      id: 'FLOOD-01',
      label: 'QTSC Demo Flood 1',
      longitude: 106.62800963894159,
      latitude: 10.853349052816199,
      widthMeters: 55,
      depthMeters: 35,
      headingDegrees: 18,
      simulatedDepthMeters: 0.30,
    },
    {
      id: 'FLOOD-02',
      label: 'QTSC Demo Flood 2',
      longitude: 106.62783518954463,
      latitude: 10.854577201665975,
      widthMeters: 42,
      depthMeters: 27,
      headingDegrees: 55,
      simulatedDepthMeters: 0.45,
    },
    {
      id: 'FLOOD-03',
      label: 'QTSC Demo Flood 3',
      longitude: 106.62967329997554,
      latitude: 10.854315816579337,
      widthMeters: 48,
      depthMeters: 32,
      headingDegrees: 18,
      simulatedDepthMeters: 0.25,
    },
  ] satisfies FloodLocation[],
} as const;
