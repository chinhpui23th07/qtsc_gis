import { describe, expect, it } from 'vitest';

import { isRoadLayerTitle, lookTilt } from './street-view.service';

describe('lookTilt', () => {
  it('looks up when dragging up and clamps extremes', () => {
    expect(lookTilt(90, -50)).toBe(100);
    expect(lookTilt(90, 10_000)).toBe(20);
    expect(lookTilt(90, -10_000)).toBe(160);
  });
});

describe('isRoadLayerTitle', () => {
  it('matches Web Scene road layers', () => {
    expect(isRoadLayerTitle('QTSC_Roads_MOCK')).toBe(true);
    expect(isRoadLayerTitle('Đường nội bộ')).toBe(true);
  });

  it('ignores buildings and app-created route layers', () => {
    expect(isRoadLayerTitle('QTSC_Campus_DigitalTwin')).toBe(false);
    expect(isRoadLayerTitle('Traffic Route')).toBe(false);
    expect(isRoadLayerTitle('Temporary Camera Tour Route Editor')).toBe(false);
  });
});
