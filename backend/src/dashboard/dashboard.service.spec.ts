import type { BuildingsService } from '../buildings/buildings.service.js';
import { estimateBuilding } from '../buildings/building-estimates.js';
import type { Reading } from '../telemetry/reading.model.js';
import { TelemetryService } from '../telemetry/telemetry.service.js';
import { pm25ToAqi } from './aqi.js';
import { DashboardService } from './dashboard.service.js';

const office = estimateBuilding({ id: 'B051', name: 'QTSC Digitech Center', lat: 0, lon: 0 });
const T0 = Date.parse('2026-11-25T03:00:00Z'); // 10:00 in Vietnam, on the hour

function setup() {
  const buildings = { findAll: () => [office] } as unknown as BuildingsService;
  const service = new DashboardService(buildings, new TelemetryService());
  return service;
}
const at = (ms: number) => new Date(T0 + ms).toISOString();
const meter = (ms: number, kwh: number, kw = office.ratedPowerKw * 0.8): Reading => ({
  deviceId: 'M-B051', buildingId: 'B051', type: 'meter', ts: at(ms), metrics: { power_kw: kw, energy_kwh_total: kwh },
});
const fire = (ms: number, heat: number, status: 'normal' | 'reset' = 'normal'): Reading => ({
  deviceId: 'F-B051', buildingId: 'B051', type: 'fire', ts: at(ms), floor: 'F03', metrics: { heat_c: heat, fire_status: status },
});

describe('pm25ToAqi', () => {
  it('follows the EPA breakpoints', () => {
    expect(pm25ToAqi(0)).toEqual({ aqi: 0, label: 'Good' });
    expect(pm25ToAqi(9)).toEqual({ aqi: 50, label: 'Good' });
    expect(pm25ToAqi(35.4)).toEqual({ aqi: 100, label: 'Moderate' });
    expect(pm25ToAqi(55.5).label).toBe('Unhealthy');
  });
});

describe('DashboardService', () => {
  it('books meter increments into the hour they happened in', () => {
    const s = setup();
    s.onReading(meter(-20 * 60_000, 1000)); // 09:40
    s.onReading(meter(-1, 1100)); // 09:59:59 -> 100 kWh in the 09:00 hour
    s.onReading(meter(30 * 60_000, 1150)); // 10:30 -> 50 kWh in the 10:00 hour
    const snap = s.snapshot(T0 + 30 * 60_000);
    expect(snap.energy.hourly.at(-1)).toEqual({ hourStart: new Date(T0 - 3600_000).toISOString(), kwh: 100 });
    expect(snap.energy.last24hKwh).toBe(150);
    expect(snap.energy.trendPct).toBeNull(); // no data for the same hour yesterday
  });

  it('compares the last full hour with the same hour yesterday', () => {
    const s = setup();
    const H = 3600_000;
    s.onReading(meter(-26 * H, 0));
    s.onReading(meter(-25 * H + 1, 100)); // yesterday 09:00 hour gets 100 (booked into -25h hour)
    s.onReading(meter(-H + 1, 200)); // offline gap: today 09:00 hour gets 100
    s.onReading(meter(-1, 310)); // + 110 -> today 09:00 hour = 210
    expect(s.snapshot(T0 + 60_000).energy.trendPct).toBe(110); // 210 vs 100
  });

  it('raises a critical fire alarm once the heat detector reaches 57 °C', () => {
    const s = setup();
    s.onReading(fire(0, 56.9));
    expect(s.snapshot(T0).alerts).toHaveLength(0);
    s.onReading(fire(10_000, 57));
    const [alert] = s.snapshot(T0).alerts;
    expect(alert).toMatchObject({ type: 'fire_alarm', severity: 'critical', message: 'Fire alarm · F03 heat detector 57 °C', resolvedAt: null });
    s.onReading(fire(20_000, 80)); // still burning: no duplicate
    expect(s.snapshot(T0).alerts).toHaveLength(1);
  });

  it('keeps the fire alarm latched after the heat drops, until the panel is reset', () => {
    const s = setup();
    s.onReading(fire(0, 60));
    s.onReading(fire(10_000, 26, 'normal'));
    expect(s.snapshot(T0).alerts[0].resolvedAt).toBeNull();
    s.onReading(fire(20_000, 26, 'reset'));
    expect(s.snapshot(T0).alerts[0].resolvedAt).toBe(at(20_000));
  });

  it('announces each alert change once on changes$, so the live stream can push it right away', () => {
    const s = setup();
    let changes = 0;
    s.changes$.subscribe(() => changes++);
    s.onReading(fire(0, 60));
    expect(changes).toBe(1);
    s.onReading(fire(10_000, 61)); // already active: no change
    expect(changes).toBe(1);
    s.onReading(fire(20_000, 26, 'reset'));
    expect(changes).toBe(2);
  });

  it('flags high energy only above 130 % of rated power, and clears below 120 %', () => {
    const s = setup();
    const r = office.ratedPowerKw;
    s.onReading(meter(0, 0, r * 1.25));
    expect(s.snapshot(T0).alerts).toHaveLength(0);
    s.onReading(meter(10_000, 1, r * 1.4));
    s.onReading(meter(20_000, 2, r * 1.25)); // between 120 and 130: stays active
    expect(s.snapshot(T0).alerts[0]).toMatchObject({ type: 'high_energy', resolvedAt: null });
    s.onReading(meter(30_000, 3, r * 1.1));
    expect(s.snapshot(T0).alerts[0].resolvedAt).not.toBeNull();
  });

  it('counts a silent building as offline and records the gap when it comes back', () => {
    const s = setup();
    s.onReading(meter(0, 0));
    expect(s.snapshot(T0 + 60_000).buildings).toEqual({ online: 1, total: 1 });
    s.checkOffline(T0 + 3 * 60_000);
    expect(s.snapshot(T0 + 3 * 60_000).buildings.online).toBe(0);
    expect(s.snapshot(T0 + 3 * 60_000).alerts[0]).toMatchObject({ type: 'offline', resolvedAt: null });
    s.onReading(meter(5 * 60_000, 1));
    expect(s.snapshot(T0 + 5 * 60_000).alerts[0]).toMatchObject({ type: 'offline', resolvedAt: at(5 * 60_000) });
  });
});
