/**
 * Single, combined fire + smoke GLB for the B084 incident.
 * Fire position and camera are calibrated using WGS84 coordinates.
 *
 * This is a temporary scenario effect.
 * Removed by Stop & Restore Map.
 */
export const BUILDING_FIRE_CONFIG = {
  buildingId: 'B084',
  buildingLabel: 'QTSC 1 (B084)',

  // Fire should be hidden when occluded by buildings
  fireVisibilityMode: 'occlusion' as 'always' | 'occlusion',

  // Calibrated fire location (WGS84)
  rooftopCenter: {
    longitude: 106.62734703034172,
    latitude: 10.854386559478847,
  },

  // Weather transition
  cloudyWeatherDelayAfterTruckMs: 5000,

  // A second, fixed world-anchored flame is added when rain changes to cloudy.
  secondaryFire: {
    enabled: true,
    offsetEastMeters: 7.374536265694298,
    offsetNorthMeters: 5.575006380159083,
    sizeMultiplier: 1.2,
  },

  // Fire elevation
  elevationMode: 'relative-to-scene' as 'relative-to-scene' | 'relative-to-ground',

  roofHeightAboveGroundMeters: 31.5,
  rooftopOffsetMeters: 4.684099395737434,

  // Scenario timing
  fireStartDelayAfterFloodMs: 1500,
  truckStartDelayAfterFireMs: 6500,

  // Camera focus when fire starts
  autoFocusBuildingFire: true,

  // Calibrated camera (WGS84)
  calibratedCamera: {
    longitude: 106.62844174919735,
    latitude: 10.853080191438798,
    z: 121.25681731384248,
    heading: 320.92006143159676,
    tilt: 64.9079201781236,
    fov: 55,
  },

  // Fallback camera settings
  focusScale: 500,
  focusHeading: 300,
  focusTilt: 81,
  focusDurationMs: 2200,

  focusTargetOffsetXMeters: 0,
  focusTargetOffsetYMeters: 12,
  focusBuildingCenterHeightMeters: 23,

  // Allow camera to change when fire truck appears
  keepFireCameraDuringTruck: false,

  // Fire animation settings
  fireGrowthDurationMs: 100,
  fireInitialIntensity: 0.1,
  firePeakIntensity: 0.35,
  fireFlickerAmount: 0,

  // Fire + smoke GLB
  modelPath: 'models/effects/Fire_Smoke.glb',

  // Screen offsets are not used for world placement
  screenOffsetXPixels: 0,
  screenOffsetYPixels: 0,

  // Fire model dimensions and rotation
  effect: {
    xMeters: 0,
    yMeters: 0,
    widthMeters: 153.5,
    depthMeters: 69.5,
    heightMeters: 87,
    headingDegrees: 35,
  },
} as const;
