import { distanceBetweenCoordinates, headingAtRouteDistance, sampleRouteCoordinates } from '@core/geo/route-geometry.util';
import { FIRE_TRUCK_SCENARIO_CONFIG } from '../config/fire-truck-scenario.config';

export type Coordinate = readonly [number, number];
export interface RoadRoute {
  points: Coordinate[];
  cumulativeMeters: number[];
  lengthMeters: number;
}

/** Parse and validate the fixed emergency route before a simulation begins. */
  export function parseFireTruckRoute(data: unknown): RoadRoute {
    if (!data || typeof data !== 'object') throw new Error('Route is not valid GeoJSON.');
    const collection = data as {
      type?: string;
      features?: { geometry?: { type?: string; coordinates?: unknown } }[];
    };
    if (collection.type !== 'FeatureCollection' || !Array.isArray(collection.features)) {
      throw new Error('Fire truck route must be a GeoJSON FeatureCollection.');
    }
    const feature = collection.features.find((item) => item.geometry?.type === 'LineString');
    const coordinates = feature?.geometry?.coordinates;
    if (!Array.isArray(coordinates)) {
      throw new Error('Fire truck route must contain a LineString with at least two points.');
    }
    const points: Coordinate[] = [];
    const cumulativeMeters: number[] = [];
    for (const raw of coordinates) {
      if (!Array.isArray(raw) || raw.length < 2) throw new Error('Invalid GeoJSON coordinate.');
      const [longitude, latitude] = raw;
      if (
        typeof longitude !== 'number' ||
        typeof latitude !== 'number' ||
        !Number.isFinite(longitude) ||
        !Number.isFinite(latitude) ||
        Math.abs(longitude) > 180 ||
        Math.abs(latitude) > 90
      ) {
        throw new Error('Expected valid WGS84 [longitude, latitude] coordinates.');
      }
      const point: Coordinate = [longitude, latitude];
      if (points.length > 0) {
        const segmentMeters = distanceBetweenCoordinates(points[points.length - 1], point);
        if (segmentMeters < 0.04) continue;
        cumulativeMeters.push(cumulativeMeters[cumulativeMeters.length - 1] + segmentMeters);
      } else {
        cumulativeMeters.push(0);
      }
      points.push(point);
    }
    if (points.length < 2) throw new Error('Fire truck route needs at least 2 distinct points.');
    return {
      points,
      cumulativeMeters,
      lengthMeters: cumulativeMeters[cumulativeMeters.length - 1],
    };
  }

export function sampleFireTruckRoute(route: RoadRoute, meters: number): Coordinate {
  return sampleRouteCoordinates(route.points, route.cumulativeMeters, route.lengthMeters, meters);
}

export function headingForFireTruck(route: RoadRoute, meters: number): number {
  return headingAtRouteDistance(
    route.points, route.cumulativeMeters, route.lengthMeters, meters, 1,
    FIRE_TRUCK_SCENARIO_CONFIG.headingSampleMeters,
  );
}
