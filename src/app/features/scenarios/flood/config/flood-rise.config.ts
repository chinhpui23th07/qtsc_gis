/**
 * Rain -> water rising -> full-size puddle.
 * Animation uses the SAME flood-water.glb model for every frame.
 * Do not change flood-scenario.config.ts: it stores your 3 custom positions.
 */
export const FLOOD_RISE_CONFIG = {
  /** Duration of GLB growth at EACH flood location (milliseconds). */
  riseDurationMs: 6500,
  /** Limit symbol rebuilds to 10fps to reduce SceneView/GPU load. */
  frameIntervalMs: 100,
  /** Start at 18% of final width/depth (irregular GLB outline retained). */
  initialFootprintRatio: 0.18,
  /** The water starts 4 cm thick and grows to waterHeightMeters. */
  initialWaterHeightMeters: 0.04,
} as const;
