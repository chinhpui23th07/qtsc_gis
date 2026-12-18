import { describe, expect, it } from 'vitest';
import {
  distanceBetweenCoordinates,
  headingAtRouteDistance,
  normalizeHeadingDegrees,
  sampleRouteCoordinates,
} from './route-geometry.util';

describe('Shared WGS84 route geometry', () => {
  const route = [
    [106.62, 10.85],
    [106.63, 10.85],
  ] as const;
  const length = distanceBetweenCoordinates(route[0], route[1]);

  it('computes a positive local route distance', () => {
    expect(length).toBeGreaterThan(1000);
  });

  it('interpolates and clamps a route by travelled distance', () => {
    expect(sampleRouteCoordinates(route, [0, length], length, length / 2)[0]).toBeCloseTo(
      106.625,
      6,
    );
    expect(sampleRouteCoordinates(route, [0, length], length, -10)).toEqual([106.62, 10.85]);
    expect(sampleRouteCoordinates(route, [0, length], length, length * 2)).toEqual([106.63, 10.85]);
  });

  it('preserves forward and reverse headings', () => {
    expect(headingAtRouteDistance(route, [0, length], length, length / 2, 1, 0.35)).toBeCloseTo(
      90,
      0,
    );
    expect(headingAtRouteDistance(route, [0, length], length, length / 2, -1, 0.35)).toBeCloseTo(
      270,
      0,
    );
    expect(normalizeHeadingDegrees(-90)).toBe(270);
  });
});
