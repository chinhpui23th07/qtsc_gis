import { DestroyRef, Injectable, effect, inject } from '@angular/core';
import { FireSimService, type FirePhase } from './fire-sim.service';

/** Body of PUT /api/scenarios/fire (backend/src/simulator/fire-scenario.ts). */
export interface FireScenarioBody {
  buildingId: string;
  floor: string;
  timeS: number;
  extinguishedAtS: number | null;
  active: boolean;
}

// The FDS run is QTSC1 (B035), floor F03; see public/fire-sim/qtsc1-f03.json meta.
const BUILDING_ID = 'B035';
const FLOOR = 'F03';
const MIN_GAP_MS = 1000;
const HEARTBEAT_MS = 15_000; // backend resets a fire it has not heard about for 60 s

/** What to tell the backend now, or null when there is nothing to say (panel never ran a fire). */
export function scenarioBody(
  status: string,
  phase: FirePhase,
  timeS: number,
  extinguishedAtS: number | null,
  sentActive: boolean,
): FireScenarioBody | null {
  const active = status === 'ready' && phase !== 'out';
  if (!active && !sentActive) return null;
  return { buildingId: BUILDING_ID, floor: FLOOR, timeS, extinguishedAtS, active };
}

/**
 * Reports the Fire Simulation clock to the backend, which heats the QTSC1 heat detector
 * so the dashboard raises the fire alarm. Failures never touch playback.
 */
@Injectable({ providedIn: 'root' })
export class FireScenarioSyncService {
  private readonly fire = inject(FireSimService);
  private last?: FireScenarioBody;
  private lastSentAt = 0;
  private pending?: ReturnType<typeof setTimeout>;
  private heartbeat?: ReturnType<typeof setInterval>;
  private warned = false;

  constructor() {
    effect(() => {
      const body = scenarioBody(
        this.fire.status(), this.fire.phase(), this.fire.time(), this.fire.extinguishedAt(), this.last?.active ?? false,
      );
      if (body) this.schedule(body);
    });
    inject(DestroyRef).onDestroy(() => {
      clearTimeout(this.pending);
      clearInterval(this.heartbeat);
    });
  }

  private schedule(body: FireScenarioBody): void {
    const flipped = body.active !== (this.last?.active ?? false);
    const wait = this.lastSentAt + MIN_GAP_MS - Date.now();
    clearTimeout(this.pending);
    if (flipped || wait <= 0) this.send(body);
    else this.pending = setTimeout(() => this.send(body), wait); // trailing send keeps the latest state
  }

  private send(body: FireScenarioBody): void {
    this.last = body;
    this.lastSentAt = Date.now();
    clearInterval(this.heartbeat);
    if (body.active) this.heartbeat = setInterval(() => this.send(this.last!), HEARTBEAT_MS);
    fetch(new URL('api/scenarios/fire', document.baseURI), {
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
      })
      .catch((error: unknown) => {
        if (this.warned) return;
        this.warned = true;
        console.warn('Fire scenario could not reach the backend; the dashboard will not show the alarm.', error);
      });
  }
}
