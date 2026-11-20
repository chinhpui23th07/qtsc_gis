/**
 * Camera parameters adapted from feature-3d_layer_3.
 * The original tour durationSeconds (30) is a MINIMUM, not the phase total.
 * 30 + 3 + 9 + 9 = 51 seconds for this camera-only tour.
 * The camera follows the current SceneView, without a building registry.
 */
export const CAMERA_TOUR_CONFIG = {
  durationSeconds: 30,
  routeGeoJsonUrl: '/camera-tour/qtsc-road-route.geojson',

  // Exact source settings.
  roadClearanceMeters: 10,
  ascentAltitude: 230,
  overviewHeightMeters: 720,
  phaseDurations: {
    roadFlight: 30,
    ascent: 3,
    orbit: 9,
    overview: 9,
  },
  camera: {
    minimumOrbitRadius: 35,
    orbitClearance: 18,
    roadTilt: 85,
    orbitTilt: 80,
    finalTilt: 38,
  },

  // Camera-only defaults retained from the current main version.
  // The reference branch calculates building orbit radii dynamically;
  // without building models, an exact numeric match is not possible.
  orbitRadiusMeters: 125,
  orbitFocusHeightMeters: 30,
  orbitDegrees: 360,
} as const;
