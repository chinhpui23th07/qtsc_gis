/** Vehicle GLB assets supplied for the QTSC traffic simulation. */
export type TrafficVehicleModelConfig = {
  id: string;
  label: string;
  modelPath: string;
  /** Target physical width. GLB is uniformly scaled from its measured native width. */
  widthMeters: number;
  /** Optional yaw correction if an individual asset's forward axis differs. */
  headingOffsetDegrees: number;
  /** Fallback dimensions used by the native ArcGIS object-symbol renderer. */
  heightMeters: number;
  lengthMeters: number;
  kind: 'car' | 'van' | 'bus' | 'pickup' | 'motorcycle' | 'scooter';
};

export const TRAFFIC_VEHICLE_MODELS: readonly TrafficVehicleModelConfig[] = [
  {
    id: 'hatchback',
    label: 'Hatchback',
    modelPath: 'models/vehicles/hatchback.glb',
    widthMeters: 1.92,
    heightMeters: 1.49,
    lengthMeters: 3.9,
    headingOffsetDegrees: 0,
    kind: 'car',
  },
  {
    id: 'sedan',
    label: 'Sedan',
    modelPath: 'models/vehicles/sedan.glb',
    widthMeters: 1.99,
    heightMeters: 1.43,
    lengthMeters: 4.5,
    headingOffsetDegrees: 0,
    kind: 'car',
  },
  {
    id: 'suv',
    label: 'SUV',
    modelPath: 'models/vehicles/suv.glb',
    widthMeters: 2.11,
    heightMeters: 1.77,
    lengthMeters: 4.7,
    headingOffsetDegrees: 0,
    kind: 'car',
  },
  {
    id: 'mpv',
    label: 'MPV',
    modelPath: 'models/vehicles/mpv.glb',
    widthMeters: 2.03,
    heightMeters: 1.68,
    lengthMeters: 4.6,
    headingOffsetDegrees: 0,
    kind: 'car',
  },
  {
    id: 'pickup',
    label: 'Pickup',
    modelPath: 'models/vehicles/pickup.glb',
    widthMeters: 2.1,
    heightMeters: 1.81,
    lengthMeters: 5.2,
    headingOffsetDegrees: 0,
    kind: 'pickup',
  },
  {
    id: 'minibus',
    label: 'Minibus',
    modelPath: 'models/vehicles/minibus.glb',
    widthMeters: 2.31,
    heightMeters: 2.58,
    lengthMeters: 6.0,
    headingOffsetDegrees: 0,
    kind: 'bus',
  },
  {
    id: 'delivery-van',
    label: 'Delivery van',
    modelPath: 'models/vehicles/delivery-van.glb',
    widthMeters: 2.23,
    heightMeters: 2.29,
    lengthMeters: 4.8,
    headingOffsetDegrees: 0,
    kind: 'van',
  },
  {
    id: 'scooter-rider',
    label: 'Scooter',
    modelPath: 'models/vehicles/scooter-rider.glb',
    widthMeters: 0.74,
    heightMeters: 1.72,
    lengthMeters: 1.9,
    headingOffsetDegrees: 0,
    kind: 'scooter',
  },
  {
    id: 'electric-scooter-rider',
    label: 'Electric scooter',
    modelPath: 'models/vehicles/electric-scooter-rider.glb',
    widthMeters: 0.72,
    heightMeters: 1.68,
    lengthMeters: 1.8,
    headingOffsetDegrees: 0,
    kind: 'scooter',
  },
  {
    id: 'underbone-rider',
    label: 'Underbone motorcycle',
    modelPath: 'models/vehicles/underbone-rider.glb',
    widthMeters: 0.73,
    heightMeters: 1.68,
    lengthMeters: 1.9,
    headingOffsetDegrees: 0,
    kind: 'motorcycle',
  },
] as const;

export const TRAFFIC_VEHICLE_CONFIG = {
  layerId: 'traffic-vehicles',
  layerTitle: 'Traffic Vehicles',
  defaultVehicleCount: 10,
  minVehicleCount: 1,
  maxVehicleCount: 30,
  defaultSpeedKmH: 18,
  minSpeedKmH: 5,
  maxSpeedKmH: 45,
  headingSampleMeters: 1.25,
  /** Small absolute lift to avoid z-fighting with the road surface. */
  elevationOffsetMeters: 0.16,
  /** Basic crossing-distance brake; this is not a full traffic-signal engine. */
  crossingSafetyDistanceMeters: 4.2,
  crossingAngleThresholdDegrees: 28,
  frameDeltaLimitSeconds: 0.1,
} as const;
