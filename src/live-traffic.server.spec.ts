import { describe, expect, it } from 'vitest';
import { parseTrafficCommand } from './live-traffic.server';

describe('parseTrafficCommand', () => {
  it('accepts valid scenario commands and clamps rush hour', () => {
    expect(parseTrafficCommand({ type: 'block', lon: 106.63, lat: 10.85 })).toEqual({ type: 'block', lon: 106.63, lat: 10.85 });
    expect(parseTrafficCommand({ type: 'rush', factor: 9 })).toEqual({ type: 'rush', factor: 3 });
    expect(parseTrafficCommand({ type: 'smart', enabled: false })).toEqual({ type: 'smart', enabled: false });
    expect(parseTrafficCommand({ type: 'route', id: 1, from: [106.63, 10.85], to: [106.631, 10.851], extra: 'x' }))
      .toEqual({ type: 'route', id: 1, from: [106.63, 10.85], to: [106.631, 10.851] });
    expect(parseTrafficCommand({ type: 'route', id: 2, from: [106.63, 10.85], building: 'B137' }))
      .toEqual({ type: 'route', id: 2, from: [106.63, 10.85], building: 'B137' });
  });

  it('rejects anything else before it reaches SUMO', () => {
    expect(parseTrafficCommand(null)).toBeUndefined();
    expect(parseTrafficCommand({ type: 'route', id: 2, from: [106.63, 10.85], building: '../etc' })).toBeUndefined();
    expect(parseTrafficCommand({ type: 'smart', enabled: 'yes' })).toBeUndefined();
    expect(parseTrafficCommand({ type: 'shell', cmd: 'rm -rf /' })).toBeUndefined();
    expect(parseTrafficCommand({ type: 'block', lon: '106', lat: 10 })).toBeUndefined();
    expect(parseTrafficCommand({ type: 'route', id: 1, from: [500, 10], to: [106, 10] })).toBeUndefined();
  });
});
