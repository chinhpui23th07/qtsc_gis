import { Injectable } from '@nestjs/common';
import { Subject } from 'rxjs';
import type { Reading } from './reading.model.js';

// shortcut: raw history lives in RAM for 1 hour and is lost on restart, move to TimescaleDB in step 4.
const HISTORY_MS = 60 * 60 * 1000;

/**
 * Receives readings from any source (simulator now, MQTT later) and keeps the latest
 * value plus a short history per device. Callers never know where readings came from.
 */
@Injectable()
export class TelemetryService {
  private readonly history = new Map<string, Reading[]>();
  private readonly stream = new Subject<Reading>();
  /** Every reading as it arrives. Dashboard, alerts and (later) the database writer subscribe here. */
  readonly readings$ = this.stream.asObservable();

  ingest(reading: Reading): void {
    const list = this.history.get(reading.deviceId) ?? [];
    list.push(reading);
    const cutoff = Date.parse(reading.ts) - HISTORY_MS;
    while (list.length && Date.parse(list[0].ts) < cutoff) list.shift();
    this.history.set(reading.deviceId, list);
    this.stream.next(reading);
  }

  /** Latest reading of every device in one building. */
  latest(buildingId: string): Reading[] {
    return [...this.history.values()]
      .map((list) => list[list.length - 1])
      .filter((r) => r?.buildingId === buildingId);
  }

  /** Last hour of readings from one building, oldest first. */
  recent(buildingId: string): Reading[] {
    return [...this.history.values()]
      .flat()
      .filter((r) => r.buildingId === buildingId)
      .sort((a, b) => a.ts.localeCompare(b.ts));
  }
}
