/** QTSC aerial tour centered on a configured geographic point. */
export const CAMERA_TOUR_CONFIG = {
  durationSeconds: 25, // Minimum; 8 + 25 + 6 + 24 + 12 = 75s
  routeGeoJsonUrl: '/camera-tour/qtsc-road-route.geojson',

  roadClearanceMeters: 60,
  ascentAltitude: 30, // Minimum height above fountain terrain during orbit (m)
  overviewHeightMeters: 400, // Meters above sampled terrain at QTSC overview center

  // Geographic centers are independent of the current camera/map center.
  fountainBuildingId: 'FOUNTAIN_CENTER',
  // Approximate initial center: replace with measured fountain coordinates.
  fountainCenter: { longitude: 106.62794, latitude: 10.85439 },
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
    roadTilt: 80,
    // Intended architectural camera angle. 0 = top-down; 90 = horizontal.
    // The service derives a matching camera height from this angle.
    orbitTilt: 75,
    finalTilt: 75,
  },
  // Radius and tilt are linked: camera height is computed from them to keep
  // the campus in frame from above.
  // How much of the opening overview stage is used to move the camera.
  // The remaining time holds the opening QTSC view before the road flight.
  initialOverviewArrivalRatio: 0.72,
  // The first/last 12% of the circle accelerate/decelerate gently.
  orbitAccelerationRatio: 0.12,
  orbitRadiusMeters: 420,
  orbitFocusHeightMeters: 1.5, // Fountain midpoint
  // 0° = east of fountain, 90° = north, 180° = west, 270° = south.
  // A full loop passes 0/90/180/270 like the four reference screenshots.
  orbitStartAngleDegrees: 0,
  orbitClockwise: true,
  overviewFocusHeightMeters: 25,
  orbitDegrees: 360,
} as const;
