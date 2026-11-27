import { ConflictException, Injectable, Logger, OnApplicationBootstrap, OnModuleDestroy } from '@nestjs/common';
import type { Building } from '../buildings/building.model.js';
import { BuildingsService } from '../buildings/buildings.service.js';
import { TelemetryService } from '../telemetry/telemetry.service.js';
import type { Reading } from '../telemetry/reading.model.js';
import { ROOM_HEAT_C, fireHeatC } from './fire-heat.js';
import type { FireScenario } from './fire-scenario.js';
import { initialState, seededRng, step, type BuildingState } from './physics.js';

const TICK_SEC = 10; // meter + people every 10 s, env every 30 s, fire every 60 s
// Replays the last 26 h at startup so charts and "vs yesterday" have data. A real system reads this from the database.
const BACKFILL_HOURS = 26;
// The web reports at least every 15 s while a fire runs; silence this long means the tab is gone.
const FIRE_STALE_MS = 60_000;

/**
 * Virtual devices for the 31 buildings. They hand readings to TelemetryService exactly as
 * the MQTT gateway will in step 5, so nothing downstream changes when real devices arrive.
 * Turn off with SIMULATOR=off.
 */
@Injectable()
export class SimulatorService implements OnApplicationBootstrap, OnModuleDestroy {
  private readonly logger = new Logger(SimulatorService.name);
  private readonly rng = seededRng(Date.now());
  private buildings: { building: Building; state: BuildingState }[] = [];
  private timer?: NodeJS.Timeout;
  private tickCount = 0;
  private enabled = false;
  /** Buildings whose heat detector the fire scenario is driving. */
  private readonly fires = new Map<string, { floor: string; heatC: number; updatedAt: number }>();

  constructor(
    private readonly buildingsService: BuildingsService,
    private readonly telemetry: TelemetryService,
  ) {}

  // Bootstrap (not module init) runs after every module is ready, so subscribers such as the dashboard see the backfill.
  onApplicationBootstrap(): void {
    if (process.env['SIMULATOR'] === 'off') return;
    this.enabled = true;
    this.buildings = this.buildingsService.findAll().map((building) => ({
      building,
      state: initialState(building, this.rng),
    }));
    const now = Date.now();
    for (let t = now - BACKFILL_HOURS * 3600_000; t < now; t += TICK_SEC * 1000) this.tick(new Date(t));
    this.tick(new Date());
    this.timer = setInterval(() => this.tick(new Date()), TICK_SEC * 1000);
    this.logger.log(`Simulating ${this.buildings.length} buildings every ${TICK_SEC} s (backfilled ${BACKFILL_HOURS} h)`);
  }

  onModuleDestroy(): void {
    clearInterval(this.timer);
  }

  /** Scenario input from the web. Refused with real devices: nobody may inject a fake fire into a live system. */
  setFireScenario(s: FireScenario): void {
    if (!this.enabled) throw new ConflictException('Fire scenario is only available while the simulator runs');
    const entry = this.buildings.find((b) => b.building.id === s.buildingId);
    if (!entry) return;
    const now = Date.now();
    if (s.active) {
      const heatC = Math.round(fireHeatC(s.timeS, s.extinguishedAtS) * 10) / 10;
      this.fires.set(s.buildingId, { floor: s.floor, heatC, updatedAt: now });
      this.sendFire(s.buildingId, s.floor, now, { heat_c: heatC, fire_status: entry.state.fireStatus });
    } else {
      this.endFire(s.buildingId, now);
    }
  }

  /** Panel reset: ends the latched alarm. */
  private endFire(buildingId: string, now: number): void {
    const fire = this.fires.get(buildingId);
    if (!fire) return;
    this.fires.delete(buildingId);
    this.sendFire(buildingId, fire.floor, now, { heat_c: ROOM_HEAT_C, fire_status: 'reset' });
  }

  private sendFire(buildingId: string, floor: string, now: number, metrics: Reading['metrics']): void {
    const ts = new Date(now).toISOString();
    this.telemetry.ingest({ deviceId: `F-${buildingId}`, buildingId, type: 'fire', floor, ts, metrics });
  }

  private tick(now: Date): void {
    const send = { env: this.tickCount % 3 === 0, fire: this.tickCount % 6 === 0 };
    this.tickCount++;
    for (const [id, fire] of this.fires) if (now.getTime() - fire.updatedAt > FIRE_STALE_MS) this.endFire(id, now.getTime());
    for (const { building, state } of this.buildings) {
      const fire = this.fires.get(building.id);
      for (const reading of step(building, state, now, TICK_SEC, this.rng, send, fire?.heatC)) {
        this.telemetry.ingest(fire && reading.type === 'fire' ? { ...reading, floor: fire.floor } : reading);
      }
    }
  }
}
