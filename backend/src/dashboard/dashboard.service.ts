import { Injectable, OnModuleDestroy, OnModuleInit } from '@nestjs/common';
import { Subject, type Subscription } from 'rxjs';
import type { Building } from '../buildings/building.model.js';
import { BuildingsService } from '../buildings/buildings.service.js';
import type { Reading } from '../telemetry/reading.model.js';
import { TelemetryService } from '../telemetry/telemetry.service.js';
import { ALERT_INFO, OFFLINE_AFTER_MS, evaluate } from './alert-rules.js';
import { pm25ToAqi } from './aqi.js';
import type { Alert, AlertType, DashboardSnapshot } from './dashboard.model.js';

const HOUR_MS = 3600_000;

const fireDetail = (r: Reading) =>
  `${r.floor ? `${r.floor} ` : ''}heat detector ${Math.round(r.metrics['heat_c'] as number)} °C`;
const KEEP_HOURS = 48;
const KEEP_ALERTS = 100;

/** Per-building values the dashboard needs, updated as readings arrive. */
interface BuildingLive {
  lastSeen: number;
  lastCounterKwh?: number;
  occupancy?: number;
  pm25?: number;
}

/**
 * Turns the reading stream into campus figures: hourly energy, AQI, occupancy, online count and alerts.
 * It only listens to TelemetryService, so it works the same for simulated and real devices.
 */
@Injectable()
export class DashboardService implements OnModuleInit, OnModuleDestroy {
  private readonly byId: Map<string, Building>;
  private readonly live = new Map<string, BuildingLive>();
  /** Campus kWh per hour, keyed by the hour's start (epoch ms). */
  private readonly hourlyKwh = new Map<number, number>();
  private readonly active = new Map<string, Alert>(); // key: buildingId:type
  private alerts: Alert[] = []; // newest last
  private readonly changed = new Subject<void>();
  /** Fires whenever an alert starts or ends. */
  readonly changes$ = this.changed.asObservable();
  private subscription?: Subscription;
  private timer?: NodeJS.Timeout;

  constructor(
    buildings: BuildingsService,
    private readonly telemetry: TelemetryService,
  ) {
    this.byId = new Map(buildings.findAll().map((b) => [b.id, b]));
  }

  onModuleInit(): void {
    this.subscription = this.telemetry.readings$.subscribe((r) => this.onReading(r));
    // Offline cannot be seen from a reading (none arrives), so check the clock.
    this.timer = setInterval(() => this.checkOffline(Date.now()), 10_000);
  }

  onModuleDestroy(): void {
    this.subscription?.unsubscribe();
    clearInterval(this.timer);
  }

  onReading(reading: Reading): void {
    const building = this.byId.get(reading.buildingId);
    if (!building) return; // unknown device: ignore rather than crash
    const t = Date.parse(reading.ts);
    const live = this.live.get(building.id) ?? { lastSeen: t };

    // A gap seen only now (e.g. during backfill) is recorded as an offline alert that already ended.
    if (t - live.lastSeen > OFFLINE_AFTER_MS && !this.active.has(`${building.id}:offline`)) {
      this.raise(building, 'offline', new Date(live.lastSeen + OFFLINE_AFTER_MS).toISOString());
    }
    this.clear(building.id, 'offline', reading.ts);
    live.lastSeen = Math.max(live.lastSeen, t);

    const m = reading.metrics;
    if (reading.type === 'meter') {
      const counter = m['energy_kwh_total'] as number;
      if (live.lastCounterKwh !== undefined && counter >= live.lastCounterKwh) {
        // shortcut: energy used across an offline gap is booked to the hour the meter came back in.
        const hour = Math.floor(t / HOUR_MS) * HOUR_MS;
        this.hourlyKwh.set(hour, (this.hourlyKwh.get(hour) ?? 0) + counter - live.lastCounterKwh);
        for (const key of this.hourlyKwh.keys()) if (key < hour - KEEP_HOURS * HOUR_MS) this.hourlyKwh.delete(key);
      }
      live.lastCounterKwh = counter;
    }
    if (reading.type === 'people') live.occupancy = m['occupancy_count'] as number;
    if (reading.type === 'env') live.pm25 = m['pm25_ugm3'] as number;
    this.live.set(building.id, live);

    const decided = evaluate(reading, building, (type) => this.active.has(`${building.id}:${type}`));
    for (const [type, present] of Object.entries(decided) as [AlertType, boolean][]) {
      if (present) this.raise(building, type, reading.ts, type === 'fire_alarm' ? fireDetail(reading) : undefined);
      else this.clear(building.id, type, reading.ts);
    }
  }

  checkOffline(now: number): void {
    for (const [id, live] of this.live) {
      if (now - live.lastSeen > OFFLINE_AFTER_MS) {
        this.raise(this.byId.get(id)!, 'offline', new Date(live.lastSeen + OFFLINE_AFTER_MS).toISOString());
      }
    }
  }

  snapshot(now = Date.now()): DashboardSnapshot {
    const thisHour = Math.floor(now / HOUR_MS) * HOUR_MS;
    const kwhAt = (hour: number) => this.hourlyKwh.get(hour);
    let last24hKwh = 0;
    for (let h = thisHour - 23 * HOUR_MS; h <= thisHour; h += HOUR_MS) last24hKwh += kwhAt(h) ?? 0;
    const lastFull = kwhAt(thisHour - HOUR_MS);
    const dayBefore = kwhAt(thisHour - 25 * HOUR_MS);
    const hourly = Array.from({ length: 8 }, (_, i) => {
      const hour = thisHour - (8 - i) * HOUR_MS;
      return { hourStart: new Date(hour).toISOString(), kwh: Math.round(kwhAt(hour) ?? 0) };
    });

    const values = [...this.live.values()];
    const pm25s = values.map((v) => v.pm25).filter((v) => v !== undefined);
    const pm25 = pm25s.length ? pm25s.reduce((a, b) => a + b, 0) / pm25s.length : 0;
    // shortcut: an offline building still counts with its last known occupancy.
    const people = values.reduce((sum, v) => sum + (v.occupancy ?? 0), 0);
    const capacity = [...this.byId.values()].reduce((sum, b) => sum + b.capacity, 0);
    const online = values.filter((v) => now - v.lastSeen <= OFFLINE_AFTER_MS).length;

    const activeAlerts = [...this.active.values()].sort((a, b) => b.startedAt.localeCompare(a.startedAt));
    const resolved = this.alerts.filter((a) => a.resolvedAt).reverse();

    return {
      ts: new Date(now).toISOString(),
      energy: {
        last24hKwh: Math.round(last24hKwh),
        trendPct: lastFull && dayBefore ? Math.round(((lastFull - dayBefore) / dayBefore) * 1000) / 10 : null,
        hourly,
      },
      airQuality: { ...pm25ToAqi(pm25), pm25: Math.round(pm25 * 10) / 10 },
      occupancy: { people, capacity, pct: capacity ? Math.round((people / capacity) * 100) : 0 },
      buildings: { online, total: this.byId.size },
      alerts: [...activeAlerts, ...resolved].slice(0, 10),
    };
  }

  private raise(building: Building, type: AlertType, at: string, detail?: string): void {
    const key = `${building.id}:${type}`;
    if (this.active.has(key)) return;
    const alert: Alert = {
      id: `${key}:${at}`,
      buildingId: building.id,
      buildingName: building.name,
      type,
      ...ALERT_INFO[type],
      ...(detail && { message: `${ALERT_INFO[type].message} · ${detail}` }),
      startedAt: at,
      resolvedAt: null,
    };
    this.active.set(key, alert);
    this.alerts.push(alert);
    this.changed.next();
    if (this.alerts.length > KEEP_ALERTS) {
      const oldestResolved = this.alerts.findIndex((a) => a.resolvedAt);
      if (oldestResolved >= 0) this.alerts.splice(oldestResolved, 1);
    }
  }

  private clear(buildingId: string, type: AlertType, at: string): void {
    const key = `${buildingId}:${type}`;
    const alert = this.active.get(key);
    if (!alert) return;
    alert.resolvedAt = at;
    this.active.delete(key);
    this.changed.next();
  }
}
