import { describe, expect, it } from 'vitest';
import { congestionColor, congestionLevel, delayPercent } from './congestion.util';

describe('congestion utils', () => {
  it('groups speeds into three levels and darkens the color as traffic slows down', () => {
    expect([.05, .25, .45].map(congestionLevel)).toEqual([3, 2, 1]);
    expect(congestionColor(3)).toBe('#8b1a1a');
    expect(congestionColor(2)).toBe('#e53935');
    expect(congestionColor(1)).toBe('#f9a825');
  });

  it('reports how much slower the usual route is', () => {
    expect(delayPercent(126.8, 53.7)).toBe(136);
    expect(delayPercent(40, 50)).toBe(0);
    expect(delayPercent(Number.NaN, 50)).toBe(0);
  });
});
