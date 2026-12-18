export type CameraTourCoordinate = [number, number] | [number, number, number];

export type CameraTourRouteGeometry =
  | { type: 'LineString'; coordinates: CameraTourCoordinate[] }
  | { type: 'MultiLineString'; coordinates: CameraTourCoordinate[][] };

export interface CameraTourRouteFeature {
  type: 'Feature';
  properties: Record<string, unknown> | null;
  geometry: CameraTourRouteGeometry;
}

export interface CameraTourRouteFeatureCollection {
  type: 'FeatureCollection';
  features: CameraTourRouteFeature[];
}

export type CameraTourRoutePaths = CameraTourCoordinate[][];
