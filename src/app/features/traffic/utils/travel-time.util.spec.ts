import { describe, expect, it } from 'vitest';
import { formatTravelDuration } from './travel-time.util';

describe('formatTravelDuration', () => {
  it('formats seconds, minutes, and hours', () => {
    expect(formatTravelDuration(12)).toBe('12s');
    expect(formatTravelDuration(61)).toBe('1m 1s');
    expect(formatTravelDuration(3661)).toBe('1h 1m 1s');
  });

  it('handles invalid input without displaying a fake estimate', () => {
    expect(formatTravelDuration(0)).toBe('--');
    expect(formatTravelDuration(Infinity)).toBe('--');
    expect(formatTravelDuration(Number.NaN)).toBe('--');
  });
});
