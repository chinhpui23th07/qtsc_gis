import { Injectable, signal } from '@angular/core';
import { DashboardData } from '@features/dashboard/models/dashboard.model';

@Injectable({ providedIn: 'root' })
export class DashboardMockService {
  // Only campus operations and AQI are simulated. Weather uses WeatherService.
  readonly data = signal<DashboardData>({
    energy: {
      label: 'Energy Use',
      value: '1,248',
      unit: 'kWh',
      trend: '+4.1% this week',
      color: '#f6ae58',
      series: [42, 57, 49, 75, 66, 83, 58, 81].map((value, i) => ({ label: `T${i + 1}`, value })),
    },
    airQuality: 42,
    occupancy: 76,
    buildingsOnline: 32,
    buildingsTotal: 35,
    alerts: [
      { title: 'High energy consumption', detail: 'Campus B · 10:24', severity: 'warning' },
      { title: 'Maintenance scheduled', detail: 'Building A · 14:00', severity: 'info' },
    ],
  });
}
