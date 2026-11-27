/** Fire truck phase of the QTSC Rain -> Flood -> Fire response scenario. */
export const FIRE_TRUCK_SCENARIO_CONFIG = {
  /** Fixed, bundled route. Independent of the editable Traffic Simulation route. */
  routePath: 'scenarios/fire-truck-route.geojson',
  /** GLB must exist under public/models/vehicles/. */
  modelPath: 'models/vehicles/fire-truck.glb',
  /** Let the finished puddles remain visible before moving to the vehicle. */
  dispatchDelayMs: 2000,
  /** Approx. 86 seconds for the supplied 1.08-km route. */
  initialSpeedKmH: 45,
  minSpeedKmH: 5,
  maxSpeedKmH: 100,
  vehicleWidthMeters: 6.0,
  vehicleHeightMeters: 7.875,
  vehicleLengthMeters: 17.55,
  /** Same elevation strategy as the existing Traffic Simulation. */
  vehicleHeightOffsetMeters: 0.12,
  /** Align the model's forward (+Z) axis with the bearing used by Traffic Simulation. */
  headingOffsetDegrees: 180,
  /**
   * CAMERA PRESET - reference framing:
   * View from the south/southeast, with the truck route in the foreground,
   * QTSC 1 fire near the upper left, and most of the campus visible.
   * Move to the overview camera three seconds after the truck appears.
   * Recalibrate if the SceneView viewport differs from the reference.
   */
  overviewCameraDelayMs: 3000,
  /**
   * Exact SceneView camera exported from the Fire/Camera editor.
   * Used ONLY for the automatic wide-angle pan after the fire truck appears.
   * ArcGIS camera position is geographic WGS84, with z in meters.
   */
  overviewCalibratedCamera: {
    longitude: 106.6322655234753,
    latitude: 10.848850793645585,
    z: 384.0604304401204,
    heading: 318.62117162153663,
    tilt: 61.19233892642671,
    fov: 55,
  },
  overviewCameraDurationMs: 2800,

  /** Manual Focus Fire Truck targets the CURRENT vehicle position. */
  focusScale: 650,
  focusTiltDegrees: 55,
  focusHeadingDegrees: 25,
  cameraIntroDurationMs: 1400,

  /**
   * Calibrated camera for the truck arriving at the LAST GeoJSON waypoint.
   * Changes only the view, NEVER the vehicle coordinates or route.
   * WGS84; z is in metres and FOV is in degrees.
   */
  arrivalCalibratedCamera: {
    longitude: 106.62831283626298,
    latitude: 10.853414070339124,
    z: 58.178906098008156,
    heading: 312.9564231820217,
    tilt: 80.77785270458318,
    fov: 55,
  },
  arrivalCameraDurationMs: 3000,
  /** Avoid rebuilding ArcGIS 3D symbols for tiny angle changes. */
  headingRefreshThresholdDegrees: 0.6,
  headingSampleMeters: 0.35,
} as const;
