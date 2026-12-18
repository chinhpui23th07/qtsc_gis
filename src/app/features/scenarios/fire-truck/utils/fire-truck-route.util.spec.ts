import { describe, expect, it } from 'vitest';
import {
  headingForFireTruck,
  parseFireTruckRoute,
  sampleFireTruckRoute,
} from './fire-truck-route.util';

describe('Fixed fire truck route', () => {
  const input = {
    type: 'FeatureCollection',
    features: [
      {
        geometry: {
          type: 'LineString',
          coordinates: [
            [106.62, 10.85],
            [106.63, 10.85],
          ],
        },
      },
    ],
  };

  it('parses a GeoJSON route with cumulative distances', () => {
    const route = parseFireTruckRoute(input);
    expect(route.lengthMeters).toBeGreaterThan(1000);
    expect(sampleFireTruckRoute(route, route.lengthMeters / 2)[0]).toBeCloseTo(106.625, 6);
    expect(headingForFireTruck(route, route.lengthMeters / 2)).toBeCloseTo(90, 0);
  });

  it('rejects coordinates outside WGS84 bounds', () => {
    expect(() =>
      parseFireTruckRoute({
        ...input,
        features: [
          {
            geometry: {
              type: 'LineString',
              coordinates: [
                [200, 10],
                [201, 10],
              ],
            },
          },
        ],
      }),
    ).toThrow('WGS84');
  });
});
