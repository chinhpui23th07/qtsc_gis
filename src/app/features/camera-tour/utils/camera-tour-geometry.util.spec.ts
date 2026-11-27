import { describe, expect, it } from 'vitest';
import {
  bearing, lookTilt, mix, pathDistances, pointAtDistance, roundCorners,
  smoothOrbitProgress, smoothRouteElevations, toGeographic, toLocal,
} from './camera-tour-geometry.util';

describe('Camera tour geometry', () => {
  it('round-trips WGS84 coordinates around the same origin', () => {
    const origin = { longitude: 106.62, latitude: 10.85 };
    const local = toLocal(106.625, 10.855, 30, origin);
    const global = toGeographic(local, origin);
    expect(global.longitude).toBeCloseTo(106.625, 7);
    expect(global.latitude).toBeCloseTo(10.855, 7);
  });

  it('samples by cumulative metres', () => {
    const points = [{ x: 0, y: 0, z: 0 }, { x: 10, y: 0, z: 20 }];
    const distances = pathDistances(points);
    expect(distances).toEqual([0, 10]);
    expect(pointAtDistance(points, distances, 5)).toEqual({ x: 5, y: 0, z: 10 });
    expect(mix(points[0], points[1], 0.5).x).toBe(5);
  });

  it('smooths corners and preserves the orbit endpoints', () => {
    const route = [{ x: 0, y: 0, z: 0 }, { x: 10, y: 0, z: 2 }, { x: 10, y: 10, z: 0 }];
    expect(roundCorners(route).length).toBeGreaterThan(route.length);
    expect(smoothRouteElevations(route).length).toBeGreaterThan(route.length);
    expect(smoothOrbitProgress(0, 0.15)).toBeCloseTo(0);
    expect(smoothOrbitProgress(1, 0.15)).toBeCloseTo(1);
    expect(bearing(route[0], route[1])).toBeCloseTo(90);
    expect(lookTilt({ x: 0, y: 0, z: 100 }, { x: 0, y: 0, z: 0 })).toBeGreaterThanOrEqual(5);
  });
});
