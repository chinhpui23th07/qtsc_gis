import { describe, expect, it } from 'vitest';
import type { DashboardSnapshot } from '@features/dashboard/models/dashboard.model';
import { toDashboardData } from './dashboard-live.service';

const snapshot: DashboardSnapshot = {
  ts: '2026-11-26T08:00:00Z',
  energy: { last24hKwh: 247837, trendPct: 2.5, hourly: [{ hourStart: '2026-11-26T07:00:00Z', kwh: 11789 }] },
  airQuality: { aqi: 51, label: 'Moderate', pm25: 9.1 },
  occupancy: { people: 100, capacity: 400, pct: 25 },
  buildings: { online: 30, total: 31 },
  alerts: [
    { id: 'a', buildingId: 'B035', buildingName: 'Tòa nhà QTSC1', type: 'fire_alarm', severity: 'critical',
      message: 'Fire alarm', startedAt: '2026-11-26T07:30:00Z', resolvedAt: null },
    { id: 'b', buildingId: 'B051', buildingName: 'QTSC Digitech Center', type: 'offline', severity: 'warning',
      message: 'Building offline', startedAt: '2026-11-26T06:00:00Z', resolvedAt: '2026-11-26T06:05:00Z' },
  ],
};

describe('toDashboardData', () => {
  it('formats backend numbers for the dashboard in Vietnam time', () => {
    const data = toDashboardData(snapshot);
    expect(data.energy.value).toBe('247,837');
    expect(data.energy.trend).toBe('+2.5% vs same hour yesterday');
    expect(data.energy.series).toEqual([{ label: '14:00: 11,789 kWh', value: 11789 }]);
    expect(data.airQualityLabel).toBe('Moderate');
    expect(data.buildingsOnline).toBe(30);
    expect(data.alerts[0]).toEqual({ id: 'a', title: 'Fire alarm', detail: 'Tòa nhà QTSC1 · 14:30 · ongoing', severity: 'critical', active: true });
    expect(data.alerts[1].detail).toBe('QTSC Digitech Center · 13:00 – 13:05');
  });

  it('says when there is no yesterday to compare with', () => {
    expect(toDashboardData({ ...snapshot, energy: { ...snapshot.energy, trendPct: null } }).energy.trend).toBe('No data for yesterday yet');
  });
});
