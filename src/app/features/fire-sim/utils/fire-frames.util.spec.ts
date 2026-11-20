import { describe, expect, it } from 'vitest';

import {
  alphaLevel,
  applyAffine,
  cameraDistanceM,
  fadeOut,
  frameIndexAt,
  loopedTimes,
  shouldHideBuilding,
} from './fire-frames.util';

describe('applyAffine', () => {
  it('applies rotation and translation', () => {
    // 90 degrees CCW: local +X maps to +Y of the target frame.
    const affine = [
      [0, -1, 500],
      [1, 0, 1000],
    ];
    expect(applyAffine(affine, 10, 0)).toEqual([500, 1010]);
    expect(applyAffine(affine, 0, 10)).toEqual([490, 1000]);
  });
});

describe('frameIndexAt', () => {
  it('maps time to frames and clamps both ends', () => {
    expect(frameIndexAt(0, 2, 76)).toBe(0);
    expect(frameIndexAt(3.9, 2, 76)).toBe(1);
    expect(frameIndexAt(4, 2, 76)).toBe(2);
    expect(frameIndexAt(999, 2, 76)).toBe(75);
    expect(frameIndexAt(-5, 2, 76)).toBe(0);
  });
});

describe('loopedTimes', () => {
  const at = (t: number) => loopedTimes(t, 110, 150, 10);

  it('plays the data once, then loops the steady part', () => {
    expect(at(50)).toEqual([{ time: 50, weight: 1 }]);
    expect(at(160)).toEqual([{ time: 120, weight: 1 }]); // 10 s into the second pass
    expect(at(150 + 40 * 5 + 3)).toEqual([{ time: 113, weight: 1 }]);
  });

  it('crossfades into the earlier frame so the loop point does not jump', () => {
    const mid = at(145);
    expect(mid).toEqual([
      { time: 145, weight: 0.5 },
      { time: 105, weight: 0.5 },
    ]);
    // Just before the wrap the earlier frame dominates; just after, loopStart is shown alone.
    const before = at(149.999);
    expect(before[1].time).toBeCloseTo(109.999, 3);
    expect(before[1].weight).toBeCloseTo(1, 3);
    expect(at(150)).toEqual([{ time: 110, weight: 1 }]);
  });
});

describe('fadeOut', () => {
  it('is 1 until started, then falls linearly to 0', () => {
    expect(fadeOut(500, null, 10)).toBe(1);
    expect(fadeOut(200, 200, 10)).toBe(1);
    expect(fadeOut(205, 200, 10)).toBe(0.5);
    expect(fadeOut(260, 200, 10)).toBe(0);
  });
});

describe('alphaLevel', () => {
  it('buckets percentages into 0..levels-1', () => {
    expect(alphaLevel(0, 5)).toBe(0);
    expect(alphaLevel(39, 5)).toBe(1);
    expect(alphaLevel(100, 5)).toBe(4);
  });
});

describe('cameraDistanceM', () => {
  it('measures metres from lon/lat/height', () => {
    const fire = { lon: 106.6273, lat: 10.8545, z: 10 };
    expect(cameraDistanceM({ ...fire }, fire)).toBe(0);
    // ~0.001 deg latitude north = ~110.6 m
    expect(cameraDistanceM({ ...fire, lat: fire.lat + 0.001 }, fire)).toBeCloseTo(110.6, 0);
    expect(cameraDistanceM({ ...fire, z: 40 }, fire)).toBe(30);
  });
});

describe('shouldHideBuilding', () => {
  it('hides when close and only shows again once clearly far (no flicker)', () => {
    expect(shouldHideBuilding(100, false, 60, 90)).toBe(false);
    expect(shouldHideBuilding(55, false, 60, 90)).toBe(true);
    expect(shouldHideBuilding(75, true, 60, 90)).toBe(true); // between thresholds: stays hidden
    expect(shouldHideBuilding(75, false, 60, 90)).toBe(false); // between thresholds: stays shown
    expect(shouldHideBuilding(95, true, 60, 90)).toBe(false);
  });
});
