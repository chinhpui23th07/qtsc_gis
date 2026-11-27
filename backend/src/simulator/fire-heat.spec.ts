import { ALARM_HEAT_C } from '../dashboard/alert-rules.js';
import { ROOM_HEAT_C, fireHeatC } from './fire-heat.js';

describe('fireHeatC', () => {
  it('starts at 30 °C and grows as t², reaching the 57 °C alarm level at 60 s', () => {
    expect(fireHeatC(0, null)).toBe(30);
    expect(fireHeatC(60, null)).toBeCloseTo(ALARM_HEAT_C, 2);
    expect(fireHeatC(59, null)).toBeLessThan(ALARM_HEAT_C);
  });

  it('caps at 250 °C', () => {
    expect(fireHeatC(1000, null)).toBe(250);
  });

  it('cools towards room temperature after extinguishing', () => {
    const atExtinguish = fireHeatC(60, null);
    const oneMinuteLater = fireHeatC(120, 60);
    expect(oneMinuteLater).toBeLessThan(atExtinguish);
    expect(oneMinuteLater).toBeGreaterThan(ROOM_HEAT_C);
    expect(fireHeatC(60 + 600, 60)).toBeLessThan(27);
  });
});
