/**
 * Camera tour: opening QTSC overview -> GeoJSON road flight -> smooth TMA orbit
 * -> final QTSC overview.
 *
 * TMA is an approximate coordinate carried over from the previous version.
 * Align tmaOrbitCenter to the real 3D building footprint if it looks off-center.
 */
export const CAMERA_TOUR_CONFIG = {
  durationSeconds: 30, // Minimum; 8 + 45 + 6 + 24 + 12 = 95s
  routeGeoJsonUrl: '/camera-tour/qtsc-road-route.geojson',

  roadClearanceMeters: 18,
  ascentAltitude: 110, // Minimum height above TMA terrain during orbit (m)
  overviewHeightMeters: 720, // Meters above sampled terrain at QTSC overview center

  // Geographic centers are independent of the current camera/map center.
  tmaOrbitCenter: {
    longitude: 106.631508,
    latitude: 10.856175,
  },
  qtscOverviewCenter: {
    longitude: 106.62794,
    latitude: 10.85439,
  },

  phaseDurations: {
    initialOverview: 8,
    roadFlight: 25,
    ascent: 6,
    orbit: 24,
    overview: 12,
  },
  camera: {
    minimumOrbitRadius: 35,
    orbitClearance: 18,
    roadTilt: 90,
    // Intended architectural camera angle. 0 = top-down; 90 = horizontal.
    // The service derives a matching camera height from this angle.
    orbitTilt: 62,
    finalTilt: 38,
  },
  // Radius and tilt are linked: camera height is computed from them to keep
  // the whole U/L-shaped building in frame while showing its facades.
  // How much of the opening overview stage is used to move the camera.
  // The remaining time holds the opening QTSC view before the road flight.
  initialOverviewArrivalRatio: 0.72,
  // The first/last 12% of the circle accelerate/decelerate gently.
  orbitAccelerationRatio: 0.12,
  orbitRadiusMeters: 175,
  orbitFocusHeightMeters: 30, // Look at a point near the building's vertical midpoint
  // 0° = east of TMA, 90° = north, 180° = west, 270° = south.
  // A full loop passes 0/90/180/270 like the four reference screenshots.
  orbitStartAngleDegrees: 0,
  orbitClockwise: true,
  overviewFocusHeightMeters: 25,
  orbitDegrees: 360,
} as const;
