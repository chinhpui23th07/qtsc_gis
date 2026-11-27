import { describe, expect, it } from 'vitest';
import { createCameraTourFlightPlan } from './camera-tour-flight-plan.util';

describe('Camera tour flight plan', () => {
  it('builds the ordered segments from prepared 3D geometry', () => {
    const p = (x: number, y: number, z: number) => ({ x, y, z });
    const segments = createCameraTourFlightPlan({
      current: p(0, 0, 100), currentFocus: p(0, 0, 0),
      qtscFocus: p(20, 20, 10), tmaFocus: p(80, 70, 30),
      overview: p(40, 40, 220), overviewTilt: 60,
      points: [p(0, 0, 4), p(20, 30, 4)], orbitStart: p(100, 70, 80),
      orbitEnd: p(100, 70, 80), radius: 20, altitude: 80,
      approachAngle: 0,
    });
    expect(segments.length).toBe(6);
    expect(segments.every((segment) => segment.duration > 0)).toBe(true);
    expect(segments[0].sample(1).position).toEqual(p(40, 40, 220));
    expect(segments.at(-1)?.sample(1).position).toEqual(p(40, 40, 220));
  });
});
