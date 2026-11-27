import { estimateBuilding, guessGroup } from '../buildings/building-estimates.js';
import { initialState, occupancyFraction, seededRng, step, vnClock } from './physics.js';

const office = estimateBuilding({ id: 'B051', name: 'QTSC Digitech Center', lat: 0, lon: 0 });
const all = { env: true, fire: true };
// Wednesday 2026-11-25 10:00 in Vietnam
const weekdayMorning = new Date('2026-11-25T03:00:00Z');

describe('building profile', () => {
  it('guesses the function group from the Vietnamese name', () => {
    expect(guessGroup('Trường Đại Học FPT')).toBe('education');
    expect(guessGroup('Chung cư Dịch vụ Green Hills')).toBe('residential');
    expect(guessGroup('Nhà hàng Mina')).toBe('restaurant');
    expect(guessGroup('Bảo tàng QTSC')).toBe('exhibition');
    expect(guessGroup('Tòa nhà QTSC1')).toBe('office');
  });

  it('keeps the same size on every restart', () => {
    expect(estimateBuilding({ id: 'B051', name: 'QTSC Digitech Center', lat: 0, lon: 0 })).toEqual(office);
  });
});

describe('daily pattern', () => {
  it('uses Vietnam time', () => {
    expect(vnClock(weekdayMorning)).toEqual({ hour: 10, weekend: false });
  });

  it('fills offices on weekday mornings and empties them at night and on weekends', () => {
    expect(occupancyFraction('office', 10, false)).toBeGreaterThan(0.8);
    expect(occupancyFraction('office', 3, false)).toBeLessThan(0.05);
    expect(occupancyFraction('office', 10, true)).toBeLessThan(0.2);
  });
});

describe('step', () => {
  it('is repeatable with the same seed', () => {
    const run = () => {
      const rng = seededRng(42);
      return step(office, initialState(office, rng), weekdayMorning, 10, rng, all);
    };
    expect(run()).toEqual(run());
  });

  it('sends all four devices with values in a realistic range', () => {
    const rng = seededRng(1);
    const readings = step(office, initialState(office, rng), weekdayMorning, 10, rng, all);
    const byType = Object.fromEntries(readings.map((r) => [r.type, r.metrics]));
    expect(Object.keys(byType).sort()).toEqual(['env', 'fire', 'meter', 'people']);
    expect(byType['meter'].power_kw).toBeGreaterThan(office.ratedPowerKw * 0.5);
    expect(byType['meter'].power_kw).toBeLessThan(office.ratedPowerKw * 1.1);
    expect(byType['people'].occupancy_count).toBeGreaterThan(office.capacity * 0.7);
    expect(byType['env'].co2_ppm).toBeGreaterThan(750);
    expect(byType['fire'].fire_status).toBe('normal');
  });

  it('keeps counting energy while the gateway is offline, but sends nothing', () => {
    const rng = seededRng(7);
    const state = initialState(office, rng);
    const before = state.energyKwhTotal;
    state.offlineUntil = weekdayMorning.getTime() + 60_000;
    expect(step(office, state, weekdayMorning, 10, rng, all)).toEqual([]);
    expect(state.energyKwhTotal).toBeGreaterThan(before);
  });

  it('never raises a fire alarm by chance and reports room temperature on the heat detector', () => {
    const rng = seededRng(5);
    const state = initialState(office, rng);
    for (let i = 0; i < 8640; i++) {
      for (const r of step(office, state, new Date(weekdayMorning.getTime() + i * 10_000), 10, rng, all)) {
        if (r.type !== 'fire') continue;
        expect(r.metrics.fire_status).not.toBe('alarm');
        expect(r.metrics.heat_c).toBeGreaterThan(20);
        expect(r.metrics.heat_c).toBeLessThan(35);
      }
    }
  });

  it('reports the scenario temperature on the heat detector when one is given', () => {
    const rng = seededRng(6);
    const fire = step(office, initialState(office, rng), weekdayMorning, 10, rng, all, 80).find((r) => r.type === 'fire');
    expect(fire?.metrics.heat_c).toBe(80);
  });

  it('never lets the energy counter go backwards over a simulated day', () => {
    const rng = seededRng(3);
    const state = initialState(office, rng);
    let last = state.energyKwhTotal;
    for (let i = 0; i < 8640; i++) {
      step(office, state, new Date(weekdayMorning.getTime() + i * 10_000), 10, rng, all);
      expect(state.energyKwhTotal).toBeGreaterThan(last);
      last = state.energyKwhTotal;
    }
  });
});
