import { isPlatformBrowser } from '@angular/common';
import { Injectable, OnDestroy, PLATFORM_ID, inject, signal } from '@angular/core';
import type { DashboardData, DashboardSnapshot } from '@features/dashboard/models/dashboard.model';

export type DashboardStatus = 'connecting' | 'live' | 'offline';

const hhmm = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' });

/** Backend numbers -> the strings and shapes the dashboard template shows. */
export function toDashboardData(s: DashboardSnapshot): DashboardData {
  const trend = s.energy.trendPct;
  return {
    energy: {
      label: 'Energy Use (24 h)',
      value: s.energy.last24hKwh.toLocaleString('en-US'),
      unit: 'kWh',
      trend: trend === null ? 'No data for yesterday yet' : `${trend > 0 ? '+' : ''}${trend}% vs same hour yesterday`,
      color: '#f6ae58',
      series: s.energy.hourly.map((h) => ({ label: `${hhmm(h.hourStart)}: ${h.kwh.toLocaleString('en-US')} kWh`, value: h.kwh })),
    },
    airQuality: s.airQuality.aqi,
    airQualityLabel: s.airQuality.label,
    occupancy: s.occupancy.pct,
    buildingsOnline: s.buildings.online,
    buildingsTotal: s.buildings.total,
    alerts: s.alerts.map((a) => ({
      id: a.id,
      title: a.message,
      detail: `${a.buildingName} · ${hhmm(a.startedAt)}${a.resolvedAt ? ` – ${hhmm(a.resolvedAt)}` : ' · ongoing'}`,
      severity: a.severity,
      active: a.resolvedAt === null,
    })),
  };
}

const EMPTY: DashboardData = {
  energy: { label: 'Energy Use (24 h)', value: '—', unit: 'kWh', trend: 'Waiting for backend…', color: '#f6ae58', series: [] },
  airQuality: 0,
  airQualityLabel: '—',
  occupancy: 0,
  buildingsOnline: 0,
  buildingsTotal: 0,
  alerts: [],
};

/** Campus figures pushed by the NestJS backend over Server-Sent Events (/api/dashboard/live). */
@Injectable({ providedIn: 'root' })
export class DashboardLiveService implements OnDestroy {
  private readonly dataValue = signal<DashboardData>(EMPTY);
  readonly data = this.dataValue.asReadonly();
  private readonly statusValue = signal<DashboardStatus>('connecting');
  readonly status = this.statusValue.asReadonly();
  private stream?: EventSource;

  constructor() {
    // No EventSource during server-side rendering or in jsdom tests.
    if (!isPlatformBrowser(inject(PLATFORM_ID)) || typeof EventSource === 'undefined') return;
    this.stream = new EventSource(new URL('api/dashboard/live', document.baseURI));
    this.stream.onmessage = (event: MessageEvent<string>) => {
      this.dataValue.set(toDashboardData(JSON.parse(event.data) as DashboardSnapshot));
      this.statusValue.set('live');
    };
    // EventSource reconnects by itself; keep the last figures on screen and flag them as stale.
    this.stream.onerror = () => this.statusValue.set('offline');
  }

  ngOnDestroy(): void {
    this.stream?.close();
  }
}
