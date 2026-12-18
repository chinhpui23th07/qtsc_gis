import type {
  CameraTourCoordinate,
  CameraTourRouteFeatureCollection,
  CameraTourRouteGeometry,
  CameraTourRoutePaths,
} from '@features/camera-tour/models/camera-tour-route.model';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isCoordinate(value: unknown): value is CameraTourCoordinate {
  if (!Array.isArray(value) || (value.length !== 2 && value.length !== 3)) return false;

  const [longitude, latitude, elevation] = value;
  return (
    typeof longitude === 'number' &&
    Number.isFinite(longitude) &&
    longitude >= -180 &&
    longitude <= 180 &&
    typeof latitude === 'number' &&
    Number.isFinite(latitude) &&
    latitude >= -90 &&
    latitude <= 90 &&
    (elevation === undefined || (typeof elevation === 'number' && Number.isFinite(elevation)))
  );
}

function isCoordinatePath(value: unknown): value is CameraTourCoordinate[] {
  return Array.isArray(value) && value.every(isCoordinate) && value.length >= 2;
}

export function parseCameraTourRoute(value: unknown): CameraTourRoutePaths {
  if (
    !isRecord(value) ||
    value['type'] !== 'FeatureCollection' ||
    !Array.isArray(value['features'])
  ) {
    throw new Error('Route file must be a GeoJSON FeatureCollection.');
  }

  if (value['features'].length === 0) return [];

  const routeFeatures = value['features'].filter(
    (feature): feature is Record<string, unknown> =>
      isRecord(feature) && feature['type'] === 'Feature' && feature['geometry'] != null,
  );
  if (routeFeatures.length !== 1) {
    throw new Error(
      'Route GeoJSON must contain exactly one LineString or MultiLineString feature.',
    );
  }

  const geometry = routeFeatures[0]['geometry'];
  if (!isRecord(geometry)) throw new Error('Route feature has an invalid geometry.');

  let paths: CameraTourRoutePaths;
  if (geometry['type'] === 'LineString' && isCoordinatePath(geometry['coordinates'])) {
    paths = [geometry['coordinates']];
  } else if (
    geometry['type'] === 'MultiLineString' &&
    Array.isArray(geometry['coordinates']) &&
    geometry['coordinates'].length > 0 &&
    geometry['coordinates'].every(isCoordinatePath)
  ) {
    paths = geometry['coordinates'];
  } else {
    throw new Error(
      'Route geometry must be a LineString or MultiLineString with at least two valid points.',
    );
  }

  if (paths.reduce((total, path) => total + path.length, 0) < 2) {
    throw new Error('Route must contain at least two waypoints.');
  }

  return paths.map((path) => path.map((coordinate) => [...coordinate] as CameraTourCoordinate));
}

export function createCameraTourRoute(
  paths: CameraTourRoutePaths,
  properties: Record<string, unknown> | null = { source: 'manually-authored-camera-route' },
): CameraTourRouteFeatureCollection {
  const validPaths = paths.filter((path) => path.length >= 2);
  if (validPaths.length === 0)
    throw new Error('Add at least two route waypoints before exporting.');

  const geometry: CameraTourRouteGeometry =
    validPaths.length === 1
      ? { type: 'LineString', coordinates: validPaths[0] }
      : { type: 'MultiLineString', coordinates: validPaths };

  return {
    type: 'FeatureCollection',
    features: [{ type: 'Feature', properties, geometry }],
  };
}
