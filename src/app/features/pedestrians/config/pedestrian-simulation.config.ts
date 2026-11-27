export type PedestrianModelConfig = {
  id: string;
  modelPath: string;
  widthMeters: number;
  heightMeters: number;
  depthMeters: number;
  headingOffsetDegrees: number;
  /** Named glTF clip in the original GLB; ArcGIS object symbols do not play it. */
  walkAnimationName: 'walk';
};

export const PEDESTRIAN_ROUTE_SOURCES: readonly string[] = [
  'pedestrians/routes/route-01.geojson',
  'pedestrians/routes/route-02.geojson',
  'pedestrians/routes/route-03.geojson',
  'pedestrians/routes/route-04.geojson',
  'pedestrians/routes/route-05.geojson',
  'pedestrians/routes/route-06.geojson',
  'pedestrians/routes/route-07.geojson',
  // Route 08 was not provided in the uploaded files for this turn.
  'pedestrians/routes/route-09.geojson',
  'pedestrians/routes/route-10.geojson',
] as const;

export const PEDESTRIAN_MODELS: readonly PedestrianModelConfig[] = [
  {
    id: 'casual-walker',
    modelPath: 'models/pedestrians/casual-walker-v1-lod0.glb',
    widthMeters: 0.65,
    heightMeters: 1.72,
    depthMeters: 0.55,
    headingOffsetDegrees: 0,
    walkAnimationName: 'walk',
  },
  {
    id: 'hiker',
    modelPath: 'models/pedestrians/hiker-v1-lod0.glb',
    widthMeters: 0.7,
    heightMeters: 1.78,
    depthMeters: 0.6,
    headingOffsetDegrees: 0,
    walkAnimationName: 'walk',
  },
  {
    id: 'dog-walker',
    modelPath: 'models/pedestrians/dog-walker-v1-lod0.glb',
    widthMeters: 0.78,
    heightMeters: 1.75,
    depthMeters: 0.75,
    headingOffsetDegrees: 0,
    walkAnimationName: 'walk',
  },
  {
    id: 'walker-lod0',
    modelPath: 'models/pedestrians/lod0.glb',
    widthMeters: 0.7,
    heightMeters: 1.78,
    depthMeters: 0.6,
    headingOffsetDegrees: 0,
    walkAnimationName: 'walk',
  },
] as const;

export const PEDESTRIAN_SIMULATION_CONFIG = {
  layerId: 'pedestrian-simulation',
  layerTitle: 'Pedestrian Simulation',
  minSpeedKmH: 3.4,
  maxSpeedKmH: 5.1,
  headingRefreshThresholdDegrees: 1,
  headingSampleMeters: 0.25,
  positionZMeters: 0,
  elevationOffsetMeters: 0,
} as const;
