import type WebScene from '@arcgis/core/WebScene.js';
import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';

import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { FireSimService } from '@features/fire-sim/services/fire-sim.service';
import { LiveTrafficService } from '@features/traffic/services/live-traffic.service';
import type { FireScenario, FloorState, RecordedTraffic } from './fire-scenario.model';
import { countdown, floorStateAt, parseScenario, truckAt } from './fire-scenario.util';
import type { FloorOverlay } from './floor-overlay';
import { createReplaySource } from './traffic-replay-source';

const SCENARIO_URL = 'fire-sim/qtsc1-fire-scenario.json';

/**
 * Pre-built QTSC1 fire scenario (simulation/build_fire_scenario.py): floor spread, fire truck and recorded
 * traffic, all derived from the Fire Simulation clock so pause, seek and speed apply to everything.
 * If the files are missing the Fire Simulation keeps working on its own (FDS smoke only).
 */
@Injectable({ providedIn: 'root' })
export class FireScenarioService {
  private readonly fire = inject(FireSimService);
  private readonly live = inject(LiveTrafficService);
  private readonly map = inject(ArcgisMapService);

  readonly scenario = signal<FireScenario | null>(null);
  readonly loaded = computed(() => this.scenario() !== null);
  readonly floors = computed<Record<string, FloorState>>(
    () => {
      const scenario = this.scenario();
      const t = this.fire.time();
      return scenario ? Object.fromEntries(scenario.floors.map((f) => [f.id, floorStateAt(f, t)])) : {};
    },
    // The clock ticks every frame; only a real state change should reach the overlay.
    { equal: (a, b) => Object.keys(a).length === Object.keys(b).length && Object.keys(a).every((k) => a[k] === b[k]) },
  );
  readonly events = computed(() => {
    const t = this.fire.time();
    return (this.scenario()?.events ?? []).map((event) => ({ ...event, past: event.t <= t }));
  });
  readonly countdown = computed(() => {
    const scenario = this.scenario();
    return scenario ? countdown(scenario, this.fire.time()) : null;
  });
  readonly trafficHint = computed(() => this.loaded() && !this.live.attached());
  readonly truckOnMap = computed(() => {
    const scenario = this.scenario();
    return !!scenario && this.fire.time() >= scenario.truck.atGateS;
  });

  private overlay?: Pick<FloorOverlay, 'update' | 'destroy'>;
  private replaying = false;
  private traffic?: RecordedTraffic;
  private generation = 0;

  constructor() {
    effect(() => {
      const ready = this.fire.status() === 'ready';
      untracked(() => (ready ? void this.load() : this.unload()));
    });
    effect(() => {
      const scenario = this.scenario();
      if (!scenario || this.fire.time() < scenario.truck.extinguishS || this.fire.extinguishedAt() !== null) return;
      // Started so the smoke fade ends exactly when the last floor goes out.
      untracked(() => this.fire.extinguish(scenario.truck.extinguishS));
    });
    effect(() => {
      // Recorded traffic only covers the scenario; after its end (or before load) the live SUMO stream shows.
      const scenario = this.scenario();
      const wanted = !!scenario && this.fire.time() < scenario.truck.endS;
      untracked(() => this.setReplay(wanted));
    });
    effect(() => {
      const states = this.floors();
      untracked(() => this.overlay?.update(states));
    });
  }

  private async load(): Promise<void> {
    const generation = ++this.generation;
    try {
      const scenario = parseScenario(await this.fetchJson(SCENARIO_URL));
      const traffic = (await this.fetchJson(scenario.trafficUrl)) as RecordedTraffic;
      if (!traffic?.snapshots?.length) throw new Error('Recorded traffic has no snapshots');
      const scene = this.map.getScene();
      if (!scene) throw new Error('The map is not ready');
      const overlay = await this.createOverlay(scene, scenario);
      if (generation !== this.generation) {
        overlay.destroy();
        return;
      }
      this.overlay = overlay;
      this.fire.scenarioEnd.set(scenario.truck.endS);
      this.traffic = traffic;
      this.scenario.set(scenario);
    } catch (error) {
      if (generation === this.generation) console.warn('[fire scenario] Not loaded; Fire Simulation runs without it.', error);
    }
  }

  private unload(): void {
    this.generation++;
    this.setReplay(false);
    this.traffic = undefined;
    this.overlay?.destroy();
    this.overlay = undefined;
    this.scenario.set(null);
  }

  /** Moves the camera to the fire truck at the current scenario time. */
  async flyToTruck(): Promise<void> {
    const view = this.map.getView();
    const truck = this.traffic && truckAt(this.traffic, this.fire.time());
    if (!view || !truck) return;
    await view.goTo({ center: [truck[2], truck[3]], scale: 900, tilt: 60 }, { duration: 1500 }).catch(() => undefined);
  }

  private setReplay(wanted: boolean): void {
    const traffic = this.traffic;
    if (wanted === this.replaying || (wanted && !traffic)) return;
    this.replaying = wanted;
    this.live.replay(wanted && traffic ? () => createReplaySource(traffic, () => this.fire.time()) : null);
  }

  /** Separate so tests can replace the ArcGIS layer. */
  protected async createOverlay(scene: WebScene, scenario: FireScenario): Promise<Pick<FloorOverlay, 'update' | 'destroy'>> {
    const { FloorOverlay } = await import('./floor-overlay');
    return FloorOverlay.create(scene, scenario);
  }

  private async fetchJson(path: string): Promise<unknown> {
    const response = await fetch(new URL(path, document.baseURI));
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
  }
}
