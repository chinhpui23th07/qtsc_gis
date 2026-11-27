import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';

import { ArcgisFeatureSelectionService } from '@core/arcgis/services/arcgis-feature-selection.service';
import { FireScenarioService } from '@features/fire-scenario/fire-scenario.service';
import { FireSimService } from '@features/fire-sim/services/fire-sim.service';
import type { EvacuationData, PersonRow, PersonState } from './evacuation.model';
import { floorCounts, parseEvacuation, personAt, totals } from './evacuation.util';

const DATA_URL = 'fire-sim/qtsc1-evacuation.json';
const QTSC1_ID = 'B035';
const REDRAW_MS = 100;

/**
 * Evacuation of QTSC1 during the pre-built fire (simulation/build_evacuation.py): people per floor, trapped
 * people and safe stairs, on the Fire Simulation clock. Loads with the fire scenario; without the file the
 * fire scenario works as before.
 */
@Injectable({ providedIn: 'root' })
export class EvacuationService {
  private readonly scenario = inject(FireScenarioService);
  private readonly fire = inject(FireSimService);
  private readonly selection = inject(ArcgisFeatureSelectionService);

  readonly data = signal<EvacuationData | null>(null);
  readonly available = computed(() => this.data() !== null);
  readonly isOpen = signal(false);
  readonly floorId = signal('F03');
  /** Scenario time, refreshed at most every REDRAW_MS so the panel does not redraw every animation frame. */
  readonly clock = signal(0);
  readonly counts = computed(() => {
    const data = this.data();
    return data ? floorCounts(data, this.clock()) : {};
  });
  readonly totals = computed(() => {
    const data = this.data();
    return data ? totals(data, this.clock()) : null;
  });
  readonly floor = computed(() => this.data()?.floors.find((f) => f.id === this.floorId()) ?? null);
  readonly dots = computed(() => {
    const data = this.data();
    const floor = this.floor();
    if (!data || !floor) return [];
    const index = data.floors.indexOf(floor);
    const t = this.clock();
    const dots: { x: number; y: number; state: PersonState }[] = [];
    data.people.forEach((row, i) => {
      if (row[0] !== index) return;
      const dot = personAt(row, this.doorOf(row, index), t, i);
      if (dot) dots.push(dot);
    });
    return dots;
  });

  private generation = 0;
  private lastClock = -Infinity;
  private trailing?: ReturnType<typeof setTimeout>;

  constructor() {
    effect(() => {
      const loaded = this.scenario.loaded();
      untracked(() => (loaded ? void this.load() : this.unload()));
    });
    effect(() => {
      const t = this.fire.time();
      untracked(() => this.updateClock(t));
    });
    effect(() => {
      const feature = this.selection.selectedFeature();
      if (feature?.attributes['Building_ID'] === QTSC1_ID && untracked(() => this.available())) untracked(() => this.open());
    });
  }

  open(floorId?: string): void {
    if (floorId) this.floorId.set(floorId);
    this.isOpen.set(true);
  }

  close(): void {
    this.isOpen.set(false);
  }

  selectFloor(id: string): void {
    this.floorId.set(id);
  }

  private doorOf(row: PersonRow, floorIndex: number): [number, number] {
    const floor = this.data()!.floors[floorIndex];
    const core = floor.cores.find((c) => c.id === row[3]);
    if (core) return core.door;
    const exits = floor.exits ?? [];
    const nearest = exits.reduce<(typeof exits)[number] | null>(
      (best, e) => (!best || Math.hypot(e.x - row[1], e.y - row[2]) < Math.hypot(best.x - row[1], best.y - row[2]) ? e : best), null);
    return nearest ? [nearest.x, nearest.y] : [row[1], row[2]];
  }

  private updateClock(t: number): void {
    clearTimeout(this.trailing);
    const now = performance.now();
    if (now - this.lastClock >= REDRAW_MS) {
      this.lastClock = now;
      this.clock.set(t);
    } else {
      // The last change (a pause or a seek) must still show.
      this.trailing = setTimeout(() => this.updateClock(this.fire.time()), REDRAW_MS);
    }
  }

  private async load(): Promise<void> {
    const generation = ++this.generation;
    try {
      const response = await fetch(new URL(DATA_URL, document.baseURI));
      if (!response.ok) throw new Error(`${DATA_URL}: HTTP ${response.status}`);
      const data = parseEvacuation(await response.json());
      if (generation === this.generation) this.data.set(data);
    } catch (error) {
      if (generation === this.generation) console.warn('[evacuation] Not loaded; the fire scenario runs without it.', error);
    }
  }

  private unload(): void {
    this.generation++;
    clearTimeout(this.trailing);
    this.data.set(null);
    this.isOpen.set(false);
  }
}
