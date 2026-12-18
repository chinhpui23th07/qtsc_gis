import { describe, expect, it } from 'vitest';
import { createCameraTourRoute, parseCameraTourRoute } from './camera-tour-route.util';

describe('camera tour GeoJSON utilities', () => {
  it('round-trips a LineString route', () => {
    const input: [number, number][] = [
      [106.62, 10.85],
      [106.63, 10.86],
    ];
    expect(parseCameraTourRoute(createCameraTourRoute([input]))).toEqual([input]);
  });

  it('preserves separate MultiLineString paths', () => {
    const paths: [number, number][][] = [
      [
        [106.62, 10.85],
        [106.63, 10.86],
      ],
      [
        [106.64, 10.85],
        [106.65, 10.86],
      ],
    ];
    expect(parseCameraTourRoute(createCameraTourRoute(paths))).toEqual(paths);
  });

  it('rejects invalid geographic coordinates', () => {
    expect(() =>
      parseCameraTourRoute({
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: {
              type: 'LineString',
              coordinates: [
                [200, 20],
                [201, 21],
              ],
            },
          },
        ],
      }),
    ).toThrow('at least two valid points');
  });
});
