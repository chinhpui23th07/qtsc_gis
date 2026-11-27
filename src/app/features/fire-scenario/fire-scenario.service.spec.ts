import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { FireSimService } from '@features/fire-sim/services/fire-sim.service';
import { LiveTrafficService } from '@features/traffic/services/live-traffic.service';
import type { FireScenario, RecordedTraffic } from './fire-scenario.model';
import { FireScenarioService } from './fire-scenario.service';

const overlay = { update: vi.fn(), destroy: vi.fn() };

const scenario = {
  version: 1,
  meta: { buildingId: 'B035', ignitionFloor: 'F03', generatedAt: '', ring: [], assumptions: [] },
  floors: [{ id: 'F03', label: 'Floor 3', use: 'ignition', z: [8, 11.2], fireLoad: 1500, changes: [[0, 'ignited']] }],
  truck: { dispatchS: 120, atGateS: 540, arrivalS: 684, attackS: 804, extinguishS: 1184, endS: 1224,
    usualRouteS: 97, truckRouteS: 144, detour: false },
  events: [{ t: 0, kind: 'ignition', text: 'Fire starts' }],
  trafficUrl: 'fire-sim/qtsc1-fire-traffic.json',
} satisfies FireScenario;
const traffic: RecordedTraffic = { version: 1, dt: 1, crosswalks: [], signalHeads: [], snapshots: [{ time: 0, vehicles: [], signals: '' }] };

function respond(body: unknown, ok = true) {
  return Promise.resolve({ ok, status: ok ? 200 : 404, json: () => Promise.resolve(body) } as Response);
}

describe('FireScenarioService', () => {
  const fire = {
    status: signal<'closed' | 'loading' | 'ready' | 'error'>('closed'),
    time: signal(0),
    extinguishedAt: signal<number | null>(null),
    scenarioEnd: signal<number | null>(null),
    extinguish: vi.fn((at?: number) => fire.extinguishedAt.set(at ?? 0)),
  };
  const live = { replay: vi.fn(), attached: signal(true) };
  let fetchMock: ReturnType<typeof vi.fn>;
  let service: FireScenarioService;

  beforeEach(() => {
    vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    vi.spyOn(FireScenarioService.prototype as unknown as { createOverlay: () => Promise<typeof overlay> }, 'createOverlay')
      .mockResolvedValue(overlay);
    fetchMock = vi.fn((url: URL) => respond(String(url).includes('traffic') ? traffic : scenario));
    vi.stubGlobal('fetch', fetchMock);
    TestBed.configureTestingModule({
      providers: [
        { provide: FireSimService, useValue: fire },
        { provide: LiveTrafficService, useValue: live },
        { provide: ArcgisMapService, useValue: { getScene: () => ({}) } },
      ],
    });
    service = TestBed.inject(FireScenarioService);
  });

  afterEach(() => {
    fire.status.set('closed');
    TestBed.tick();
    fire.time.set(0);
    fire.extinguishedAt.set(null);
    fire.scenarioEnd.set(null);
    vi.clearAllMocks();
    vi.unstubAllGlobals();
    TestBed.resetTestingModule();
  });

  async function open() {
    fire.status.set('ready');
    TestBed.tick();
    await vi.waitFor(() => expect(service.loaded() || fetchMock.mock.results.length > 0).toBe(true));
    await new Promise((resolve) => setTimeout(resolve));
    TestBed.tick();
  }

  it('loads on ready: scenario end set and recorded traffic replayed', async () => {
    await open();
    expect(service.loaded()).toBe(true);
    expect(fire.scenarioEnd()).toBe(1224);
    expect(live.replay).toHaveBeenCalledWith(expect.any(Function));
  });

  it('keeps FDS-only mode when the scenario file is missing', async () => {
    fetchMock.mockImplementation(() => respond(null, false));
    await open();
    expect(service.loaded()).toBe(false);
    expect(live.replay).not.toHaveBeenCalled();
    expect(fire.scenarioEnd()).toBeNull();
  });

  it('keeps FDS-only mode when the scenario file is malformed', async () => {
    fetchMock.mockImplementation(() => respond({ version: 2 }));
    await open();
    expect(service.loaded()).toBe(false);
    expect(live.replay).not.toHaveBeenCalled();
  });

  it('restores live traffic and removes the overlay on close', async () => {
    await open();
    fire.status.set('closed');
    TestBed.tick();
    expect(live.replay).toHaveBeenLastCalledWith(null);
    expect(overlay.destroy).toHaveBeenCalled();
    expect(service.loaded()).toBe(false);
  });

  it('extinguishes once at extinguishS', async () => {
    await open();
    fire.time.set(1185);
    TestBed.tick();
    expect(fire.extinguish).toHaveBeenCalledExactlyOnceWith(1184);
    fire.time.set(1190);
    TestBed.tick();
    expect(fire.extinguish).toHaveBeenCalledOnce();
  });

  it('extinguishes again after a seek back before extinguishS', async () => {
    await open();
    fire.time.set(1185);
    TestBed.tick();
    fire.extinguishedAt.set(null); // FireSimService.seek() clears it
    fire.time.set(900);
    TestBed.tick();
    fire.time.set(1200);
    TestBed.tick();
    expect(fire.extinguish).toHaveBeenCalledTimes(2);
  });

  it('goes back to live traffic when the scenario ends, and replays again after a seek back', async () => {
    await open();
    fire.time.set(1224);
    TestBed.tick();
    expect(live.replay).toHaveBeenLastCalledWith(null);
    fire.time.set(500);
    TestBed.tick();
    expect(live.replay).toHaveBeenLastCalledWith(expect.any(Function));
    expect(live.replay).toHaveBeenCalledTimes(3);
  });

  it('updates the floor overlay only when a floor changes state', async () => {
    await open();
    const calls = overlay.update.mock.calls.length;
    fire.time.set(1);
    TestBed.tick();
    fire.time.set(2);
    TestBed.tick();
    expect(overlay.update.mock.calls.length).toBe(calls);
  });

  it('asks to turn on SUMO vehicles when the traffic layer is not attached', async () => {
    live.attached.set(false);
    await open();
    expect(service.trafficHint()).toBe(true);
    live.attached.set(true);
  });
});
