import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { FeatureInfo } from '@core/arcgis/models/feature-info.model';
import { ArcgisFeatureSelectionService } from '@core/arcgis/services/arcgis-feature-selection.service';
import { FireScenarioService } from '@features/fire-scenario/fire-scenario.service';
import { FireSimService } from '@features/fire-sim/services/fire-sim.service';
import type { EvacuationData } from './evacuation.model';
import { EvacuationService } from './evacuation.service';

const floor = (id: string) => ({ id, label: id, outline: [], walls: [],
  cores: [{ id: 'W' as const, bbox: [-25, 0, -22, 4] as [number, number, number, number], door: [-22, 2] as [number, number] }], occupants: 1 });
const data: EvacuationData = {
  version: 1,
  meta: { generatedAt: '', assumptions: [], totals: { people: 2, trappedPeak: 0, allOutS: 300 } },
  floors: [floor('F03'), floor('F04')],
  stairs: [{ id: 'W', smokeFrom: {} }, { id: 'E', smokeFrom: {} }],
  people: [[0, 0, 0, 'W', 100, 120, 150, 200, 0, null], [1, 5, 5, 'W', 100, 120, 160, 300, 0, null]],
};
const click = (buildingId: string) => ({ id: '1', title: '', kind: 'building', layerName: '', attributes: { Building_ID: buildingId }, attributesList: [] }) as unknown as FeatureInfo;

describe('EvacuationService', () => {
  const loaded = signal(false);
  const fire = { time: signal(0) };
  const selection = { selectedFeature: signal<FeatureInfo | null>(null) };
  let fetchMock: ReturnType<typeof vi.fn>;
  let service: EvacuationService;

  beforeEach(() => {
    vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    fetchMock = vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data) } as Response));
    vi.stubGlobal('fetch', fetchMock);
    TestBed.configureTestingModule({
      providers: [
        { provide: FireScenarioService, useValue: { loaded, floors: signal({}) } },
        { provide: FireSimService, useValue: fire },
        { provide: ArcgisFeatureSelectionService, useValue: selection },
      ],
    });
    service = TestBed.inject(EvacuationService);
  });

  afterEach(() => {
    loaded.set(false);
    selection.selectedFeature.set(null);
    TestBed.tick();
    vi.unstubAllGlobals();
    TestBed.resetTestingModule();
  });

  async function load() {
    loaded.set(true);
    TestBed.tick();
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve));
  }

  it('loads when the fire scenario loads', async () => {
    await load();
    expect(service.available()).toBe(true);
  });

  it('stays unavailable when the file is missing', async () => {
    fetchMock.mockImplementation(() => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve(null) } as Response));
    await load();
    expect(service.available()).toBe(false);
  });

  it('opens on a QTSC1 click only when available', async () => {
    selection.selectedFeature.set(click('B035'));
    TestBed.tick();
    expect(service.isOpen()).toBe(false);
    selection.selectedFeature.set(null);
    await load();
    selection.selectedFeature.set(click('B010'));
    TestBed.tick();
    expect(service.isOpen()).toBe(false);
    selection.selectedFeature.set(click('B035'));
    TestBed.tick();
    expect(service.isOpen()).toBe(true);
  });

  it('closes and clears when the fire scenario unloads', async () => {
    await load();
    service.open();
    loaded.set(false);
    TestBed.tick();
    expect(service.isOpen()).toBe(false);
    expect(service.available()).toBe(false);
  });

  it('draws dots only for the selected floor', async () => {
    await load();
    fire.time.set(50);
    TestBed.tick();
    service.selectFloor('F03');
    expect(service.dots().map((d) => [d.x, d.y])).toEqual([[0, 0]]);
    service.selectFloor('F04');
    expect(service.dots().map((d) => [d.x, d.y])).toEqual([[5, 5]]);
  });
});
