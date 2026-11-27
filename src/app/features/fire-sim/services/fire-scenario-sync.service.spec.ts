import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FireSimService } from './fire-sim.service';
import { FireScenarioSyncService, scenarioBody } from './fire-scenario-sync.service';

describe('scenarioBody', () => {
  it('reports a running fire in QTSC1 floor F03', () => {
    expect(scenarioBody('ready', 'growing', 70, null, false)).toEqual({
      buildingId: 'B035', floor: 'F03', timeS: 70, extinguishedAtS: null, active: true,
    });
  });

  it('ends the scenario once the fire is out', () => {
    expect(scenarioBody('ready', 'out', 300, 200, true)?.active).toBe(false);
  });

  it('ends the scenario when the panel closes after a fire was reported', () => {
    expect(scenarioBody('closed', 'growing', 0, null, true)).toMatchObject({ active: false });
  });

  it('sends nothing while the panel is closed and no fire was ever reported', () => {
    expect(scenarioBody('closed', 'growing', 0, null, false)).toBeNull();
    expect(scenarioBody('loading', 'growing', 0, null, false)).toBeNull();
  });
});

describe('FireScenarioSyncService', () => {
  const fire = {
    status: signal<'closed' | 'loading' | 'ready' | 'error'>('ready'),
    phase: signal<'growing' | 'burning' | 'extinguishing' | 'out'>('growing'),
    time: signal(70),
    extinguishedAt: signal<number | null>(null),
  };
  const fetchMock = vi.fn(() => Promise.reject(new Error('backend down')));
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);

  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', fetchMock);
    TestBed.configureTestingModule({ providers: [{ provide: FireSimService, useValue: fire }] });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it('sends at most once a second and warns only once when the backend is down', async () => {
    TestBed.inject(FireScenarioSyncService);
    TestBed.tick();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(init.method).toBe('PUT');
    expect(JSON.parse(init.body as string)).toMatchObject({ timeS: 70, active: true });

    fire.time.set(70.5);
    TestBed.tick();
    expect(fetchMock).toHaveBeenCalledTimes(1); // throttled
    await vi.advanceTimersByTimeAsync(1000);
    expect(fetchMock).toHaveBeenCalledTimes(2); // trailing send carries the latest time
    expect(JSON.parse((fetchMock.mock.calls[1] as unknown as [URL, RequestInit])[1].body as string).timeS).toBe(70.5);

    expect(warn).toHaveBeenCalledTimes(1);
    expect(fire.time()).toBe(70.5); // playback untouched by failures
  });

  it('sends a heartbeat every 15 s while paused so the backend knows the tab is alive', async () => {
    TestBed.inject(FireScenarioSyncService);
    TestBed.tick();
    await vi.advanceTimersByTimeAsync(15_000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
